"""Step 2b: operating regimes and regime-specific baselines (no labels, no pump log).

Why: the single baseline of step 2 was trained on windows of every vibration size
(0.003 g to 2.8 g) and barely reacted to a 10 times louder signal (step 3). The pump
state is unknown, so we cannot choose "healthy running" windows. What we can do is
describe the groups that are visible in the data and build a baseline inside each.
These are REGIMES OF THE SENSOR READINGS. They are not pump states.

How the regimes are defined (vibration only, no labels, no model scores):
  * Quantity : largest axis std of each message (g). It does not depend on axis order.
  * Messages : TRAINING DAYS ONLY. Main period, not missing, not repeats (so before the
               gravity check). The first version of this step used every main-period
               message, test days included; that leaked distribution information and was
               replaced. The old limits are still printed as a reference.
  * Method   : Gaussian kernel density estimate of log10(largest std) with Scott's rule
               for the bandwidth. The regime limits are the FIRST N_LIMITS VALLEYS (3).
               On the training days the second boundary is not stable: valleys near
               0.01 g and near 0.035 g both appear, depending on the bandwidth. Neither
               can be dropped without a reason, so both are kept (declared choice, made
               AFTER seeing this instability). Above the third valley the loud range is
               kept as one regime.
  * Regimes  : R0 below the first valley, then one regime between each pair of valleys,
               and the last regime above the last valley (N_LIMITS + 1 regimes).

Independent check: the microphone spectral centroid. It is NOT used to define the
regimes or in any model. Its two groups are found with Otsu's threshold, and the share of
each regime that falls in the low-centroid group is reported.

Baselines (same features, defaults and seeds as step 2; 22 vibration features):
  * Only passed messages (use_vibration) are used.
  * A regime gets an Isolation Forest only if it has at least 1,000 passed messages in
    BOTH the tune and the test split (so the 99th percentile threshold from tune is
    based on at least 10 messages and the test result is not a handful of messages).
  * Other regimes are only described (counts per split), not modelled.

Amplitude response: as in step 3, the vibration part of every axis of each held-out
test message is multiplied by k (exact for std and band energies, see step 3). A
multiplied message may leave its regime. Both numbers are reported: how often the
regime baseline alarms, and how often the multiplied message leaves the regime.
"""
import json

import numpy as np
import pandas as pd
from scipy.signal import argrelextrema
from scipy.stats import gaussian_kde
from sklearn.ensemble import IsolationForest

from paths import FLAGGED, MODEL_TABLE, RESULTS

SEEDS = (0, 1, 2, 3, 4)
THRESHOLD_PERCENTILE = 99.0
MIN_MESSAGES = 1000
N_LIMITS = 3                                  # number of valleys used as regime limits
SCALES = (1.0, 1.25, 1.5, 2.0, 3.0, 5.0, 10.0)
BANDWIDTHS_DECADES = (0.05, 0.08, 0.12)      # sensitivity only
MAX_GAP_SECONDS = 35                          # consecutive messages (30 s cadence)

STD_COLUMNS = ["std_min", "std_mid", "std_max", "total_std"]
ENERGY_COLUMNS = ["band_low_energy_min", "band_low_energy_mid", "band_low_energy_max",
                  "band_mid_energy_min", "band_mid_energy_mid", "band_mid_energy_max",
                  "band_high_energy_min", "band_high_energy_mid", "band_high_energy_max",
                  "total_band_low", "total_band_mid", "total_band_high"]


def read_time_table(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, keep_default_na=False, na_values=[""])
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    return df


def kde_valleys(log_values: np.ndarray, bandwidth_decades=None) -> list:
    grid = np.linspace(log_values.min() - 0.2, log_values.max() + 0.2, 4000)
    bw = "scott" if bandwidth_decades is None else bandwidth_decades / log_values.std(ddof=1)
    density = gaussian_kde(log_values, bw_method=bw)(grid)
    return [float(10 ** grid[i]) for i in argrelextrema(density, np.less)[0]]


def otsu_threshold(values: np.ndarray) -> float:
    values = np.sort(values)
    best, best_t = -1.0, None
    for t in np.arange(500, 2000, 10):
        a, b = values[values < t], values[values >= t]
        if len(a) < 50 or len(b) < 50:
            continue
        score = len(a) * len(b) * (a.mean() - b.mean()) ** 2
        if score > best:
            best, best_t = score, float(t)
    return best_t


def scale_amplitude(features: pd.DataFrame, k: float) -> pd.DataFrame:
    out = features.copy()
    out[STD_COLUMNS] = out[STD_COLUMNS] * k
    out[ENERGY_COLUMNS] = out[ENERGY_COLUMNS] * k ** 2
    return out


def main() -> None:
    flagged = read_time_table(FLAGGED)
    main_period = flagged[flagged["in_main_period"]].copy()
    axis_std = main_period[[f"accel_{a}_std" for a in "xyz"]]
    main_period["largest_std"] = axis_std.max(axis=1)

    # ---- regime limits -------------------------------------------------------------
    candidates = main_period[~main_period["vib_missing"] & ~main_period["vib_repeated"]]
    train_cand = candidates[candidates["split"] == "train"]       # limits use training days only
    log_std = np.log10(train_cand["largest_std"].to_numpy())
    valleys = kde_valleys(log_std)
    assert len(valleys) >= N_LIMITS, f"expected at least {N_LIMITS} valleys"
    limits = valleys[:N_LIMITS]
    n_regimes = N_LIMITS + 1
    # Reference only (the first version of this step): valleys from ALL main-period messages.
    old_valleys = kde_valleys(np.log10(candidates["largest_std"].to_numpy()))

    def regime_of(values) -> np.ndarray:
        return np.digitize(values, limits)                  # 0 .. N_LIMITS

    # ---- independent check with the microphone -------------------------------------
    mic = candidates["mic_spectral_centroid_hz"].to_numpy()
    mic_threshold = otsu_threshold(mic)
    mic_low = mic < mic_threshold
    cand_regime = regime_of(candidates["largest_std"].to_numpy())   # all candidates, check only

    out = ["# Step 2b: operating regimes and regime-specific baselines", "",
           "Regimes describe the sensor readings. They are NOT pump states (no pump log exists).", "",
           "## Regime limits (largest axis std, g)",
           f"- Messages used, TRAINING DAYS ONLY (main period, not missing, not repeats): "
           f"{len(train_cand):,} of {len(candidates):,}",
           "- Valleys of the density of log10(largest std), Scott bandwidth: "
           + ", ".join(f"{v:.4f}" for v in valleys),
           "- Limits used (first " + str(N_LIMITS) + " valleys): "
           + ", ".join(f"{v:.4f} g" for v in limits),
           "- R0: below limit 1 (noise-floor group). Then one regime per gap between limits. "
           f"R{N_LIMITS}: above the last limit (loud group).",
           "- Reference, first version (valleys from ALL main-period messages, test days included): "
           + ", ".join(f"{v:.4f}" for v in old_valleys[:3]), "",
           "Sensitivity of the first valleys to the bandwidth, training days only "
           "(decades of log10 std):", "",
           "| Bandwidth | Valley 1 (g) | Valley 2 (g) | Valley 3 (g) |", "|---|---:|---:|---:|",
           "| Scott's rule (used) | " + " | ".join(f"{v:.4f}" for v in valleys[:3]) + " |"]
    for bw in BANDWIDTHS_DECADES:
        v = kde_valleys(log_std, bw)
        out.append(f"| {bw} | " + " | ".join(f"{x:.4f}" for x in v[:3]) + " |")

    out += ["", "## Independent check with the microphone (not used by any model)",
            f"- Microphone centroid split (Otsu): {mic_threshold:.0f} Hz",
            "", "| Regime | Messages | Share with a low microphone centroid |", "|---|---:|---:|"]
    for r in range(n_regimes):
        sel = cand_regime == r
        out.append(f"| R{r} | {int(sel.sum()):,} | {mic_low[sel].mean():.1%} |")

    # ---- passed messages and the model table -----------------------------------------
    table = read_time_table(MODEL_TABLE)
    split = table["split"].astype(str).to_numpy()
    features = table.drop(columns="split")
    largest = flagged.loc[table.index, [f"accel_{a}_std" for a in "xyz"]].max(axis=1).to_numpy()
    regime = regime_of(largest)

    out += ["", "## Passed messages by regime and split", "",
            "| Regime | Train | Tune | Test | Baseline model? |", "|---|---:|---:|---:|---|"]
    modelled = []
    for r in range(n_regimes):
        counts = [int(((regime == r) & (split == s)).sum()) for s in ("train", "tune", "test")]
        ok = counts[1] >= MIN_MESSAGES and counts[2] >= MIN_MESSAGES
        if ok:
            modelled.append(r)
        out.append(f"| R{r} | {counts[0]:,} | {counts[1]:,} | {counts[2]:,} | "
                   f"{'yes' if ok else 'no, fewer than ' + format(MIN_MESSAGES, ',') + ' in tune or test'} |")

    # ---- regime changes between consecutive messages ----------------------------------
    cand_idx = candidates.index
    gaps = np.diff(cand_idx.view("int64")) / 1e9
    consecutive = gaps <= MAX_GAP_SECONDS
    changes = (cand_regime[1:] != cand_regime[:-1]) & consecutive
    out += ["", "## Regime changes between consecutive messages",
            f"- Pairs of consecutive messages (gap up to {MAX_GAP_SECONDS} s): {int(consecutive.sum()):,}",
            f"- Pairs with a different regime: {int(changes.sum()):,} "
            f"({changes.sum() / max(consecutive.sum(), 1):.2%})"]

    # ---- descriptive summary of every regime ---------------------------------------
    out += ["", "## Largest axis std of passed messages by regime and split (median, g)", "",
            "| Regime | Train | Tune | Test |", "|---|---:|---:|---:|"]
    for r in range(n_regimes):
        cells = []
        for s in ("train", "tune", "test"):
            sel = (regime == r) & (split == s)
            cells.append(f"{np.median(largest[sel]):.4f}" if sel.any() else "none")
        out.append(f"| R{r} | " + " | ".join(cells) + " |")

    # ---- baselines -------------------------------------------------------------------
    for r in modelled:
        in_r = regime == r
        train_x = features[in_r & (split == "train")]
        forests = [IsolationForest(random_state=s).fit(train_x.to_numpy()) for s in SEEDS]

        def score(x: pd.DataFrame) -> np.ndarray:
            return np.mean([-f.score_samples(x.to_numpy()) for f in forests], axis=0)

        threshold = np.percentile(score(features[in_r & (split == "tune")]), THRESHOLD_PERCENTILE)
        out += ["", f"## Baseline for regime R{r}",
                f"- Training messages: {len(train_x):,}",
                f"- Threshold (99th percentile of R{r} tune scores): {threshold:.4f}", "",
                "| Group | Messages | Alarm rate |", "|---|---:|---:|"]
        for s in ("train", "tune", "test"):
            x = features[in_r & (split == s)]
            out.append(f"| {s} | {len(x):,} | {(score(x) > threshold).mean():.2%} |")

        # Alarm rate per local day, to see whether alarms bunch up on certain days.
        r_index = features.index[in_r]
        r_scores = score(features[in_r])
        local_day = (r_index + pd.Timedelta(hours=5.5)).date
        daily = (pd.DataFrame({"day": local_day, "split": split[in_r], "alarm": r_scores > threshold})
                 .groupby("day").agg(split=("split", "first"), messages=("alarm", "size"),
                                     alarm_rate=("alarm", "mean")))
        out += ["", f"### R{r} alarm rate per day (days with at least 50 messages)", "",
                "| Day | Split | Messages | Alarm rate |", "|---|---|---:|---:|"]
        out += [f"| {d} | {row.split} | {row.messages:,} | {row.alarm_rate:.1%} |"
                for d, row in daily.iterrows() if row.messages >= 50]

        base = features[in_r & (split == "test")]
        base_largest = largest[in_r & (split == "test")]
        out += ["", f"### Response to amplitude scaling k (R{r} test messages, n = {len(base):,})", "",
                "| k | Baseline alarms | Left regime R" + str(r) + " (above its upper limit) |",
                "|---:|---:|---:|"]
        upper = (limits + [np.inf])[r]
        for k in SCALES:
            alarms = (score(scale_amplitude(base, k)) > threshold).mean()
            left = (base_largest * k > upper).mean()
            out.append(f"| {k} | {alarms:.1%} | {left:.1%} |")

        # Comparison: the step 2 model (trained on every regime) on the same messages.
        all_train = features[split == "train"]
        old = [IsolationForest(random_state=s).fit(all_train.to_numpy()) for s in SEEDS]
        old_score = lambda x: np.mean([-f.score_samples(x.to_numpy()) for f in old], axis=0)
        old_thr = np.percentile(old_score(features[split == "tune"]), THRESHOLD_PERCENTILE)
        out += ["", f"### For comparison: step 2 model (all regimes) on the same R{r} test messages", "",
                "| k | Alarms |", "|---:|---:|"]
        for k in SCALES:
            out.append(f"| {k} | {(old_score(scale_amplitude(base, k)) > old_thr).mean():.1%} |")

    out += ["", "## Settings", "```json",
            json.dumps({"seeds": list(SEEDS), "threshold_percentile": THRESHOLD_PERCENTILE,
                        "min_messages_tune_and_test": MIN_MESSAGES, "scales": list(SCALES),
                        "regime_limits_g": limits, "n_limits": N_LIMITS,
                        "limits_from": "training days only", "mic_threshold_hz": mic_threshold},
                       indent=2), "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "regimes_summary.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()