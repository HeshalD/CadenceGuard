"""Step 3: replay the data through a two-tier gate and test its response to
labelled artificial amplitude increases.

IMPORTANT: the proposal's Tier 0 gate uses acoustic-emission counts per second. In this
export that count cannot be replayed: the firmware sets the AE threshold to the 95th
percentile of the same 1 s window, so about 250 of 5,000 samples always exceed it
(the summary below prints how close the data are to 250). The gate here is therefore a
SUBSTITUTE built from the vibration features, not the proposed gate.

Tier 0 (cheap gate): total vibration size, total_std = sqrt(std_x^2 + std_y^2 + std_z^2).
        It needs no FFT. Messages with total_std above the gate threshold go to Tier 1.
Tier 1: the Isolation Forest from step 2 (same settings, same 5 seeds, trained on the
        training days only, alarm threshold = 99th percentile of the tune scores).
End-to-end alarm = Tier 0 opens AND the Isolation Forest score is above its threshold.

Gate threshold (declared design choice, set from the TRAINING messages only):
  main      : 99th percentile of total_std
  alternatives reported for sensitivity: 95th and 99.9th percentile, mean + 3 SD,
  and 1.25 x mean (the last two are the statistics named in the proposal, section 5.2).

Artificial disturbance (the only one that can be written exactly):
  Multiply the vibration part of every axis (the signal after the mean is removed) by k.
  The mean (gravity) stays the same. For such a signal, exactly:
    std x k, band energies x k^2 (energy is magnitude squared), skewness and
    kurtosis unchanged. The sorted axis order does not change.
  k = 1 means no change and gives the normal alarm rate.

What this does and does not show:
  * It shows how large a uniform amplitude rise must be before the gate and the
    Isolation Forest react, on windows the data say are normal-looking.
  * It does NOT show detection of real faults. A real fault changes the signal in
    other ways (impulses, new frequencies) that are not simulated here.
  * Base windows are TEST messages, so the thresholds (set on train and tune) are
    not tuned on them. The test days are still not fully unseen (CLEANING_METHOD.md 6).
"""
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from paths import FLAGGED, MODEL_TABLE, RESULTS

SEEDS = (0, 1, 2, 3, 4)            # same as step 2
IF_THRESHOLD_PERCENTILE = 99.0     # same as step 2
GATE_PERCENTILE = 99.0
GATE_ALTERNATIVES = {"95th percentile": 95.0, "99.9th percentile": 99.9}
SCALES = (1.0, 1.1, 1.25, 1.5, 2.0, 3.0, 5.0, 10.0)
SENSITIVITY_SCALES = (1.5, 2.0, 3.0)

ENERGY_COLUMNS = [c for c in ["band_low_energy_min", "band_low_energy_mid", "band_low_energy_max",
                              "band_mid_energy_min", "band_mid_energy_mid", "band_mid_energy_max",
                              "band_high_energy_min", "band_high_energy_mid", "band_high_energy_max",
                              "total_band_low", "total_band_mid", "total_band_high"]]
STD_COLUMNS = ["std_min", "std_mid", "std_max", "total_std"]


def read_time_table(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, keep_default_na=False, na_values=[""])
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    return df


def scale_amplitude(features: pd.DataFrame, k: float) -> pd.DataFrame:
    out = features.copy()
    out[STD_COLUMNS] = out[STD_COLUMNS] * k
    out[ENERGY_COLUMNS] = out[ENERGY_COLUMNS] * k ** 2
    return out


def main() -> None:
    table = read_time_table(MODEL_TABLE)
    flagged = read_time_table(FLAGGED)
    split = table["split"].astype(str)
    features = table.drop(columns="split")
    very_low = flagged.loc[table.index, "vib_review_low"].to_numpy()

    # --- Tier 1: identical to step 2 -------------------------------------------------
    forests = []
    for seed in SEEDS:
        forest = IsolationForest(random_state=seed)
        forest.fit(features[split == "train"].to_numpy())
        forests.append(forest)

    def score(x: pd.DataFrame) -> np.ndarray:
        return np.mean([-f.score_samples(x.to_numpy()) for f in forests], axis=0)

    base_score = score(features)
    if_threshold = np.percentile(base_score[(split == "tune").to_numpy()], IF_THRESHOLD_PERCENTILE)

    # --- Tier 0 thresholds from training messages only ---------------------------------
    train_total = features.loc[split == "train", "total_std"]
    gates = {f"{GATE_PERCENTILE}th percentile (main)": np.percentile(train_total, GATE_PERCENTILE)}
    for name, p in GATE_ALTERNATIVES.items():
        gates[name] = np.percentile(train_total, p)
    gates["mean + 3 SD"] = train_total.mean() + 3 * train_total.std()
    gates["1.25 x mean"] = 1.25 * train_total.mean()
    main_name = next(iter(gates))

    total = features["total_std"].to_numpy()
    out = ["# Step 3: gate replay and response to artificial amplitude increases", "",
           "Tier 0 gate on total vibration size, Tier 1 Isolation Forest from step 2.",
           "The disturbance is an exact amplitude scaling of the vibration part of every axis.",
           "It is NOT a real fault. Rates here describe this artificial change only.", "",
           f"- Isolation Forest threshold (99th percentile of tune scores): {if_threshold:.4f}",
           f"- Training messages: {int((split == 'train').sum()):,}", "",
           "## Gate thresholds (total_std in g, from training messages only)",
           "| Rule | Threshold |", "|---|---:|"]
    out += [f"| {n} | {t:.4f} |" for n, t in gates.items()]

    # --- Replay of unmodified messages --------------------------------------------------
    ae = flagged.loc[flagged["in_main_period"], "ae_cps"].dropna()
    out += ["", "## Why the proposed AE counts-per-second gate is not replayed",
            f"- Main-period messages with an AE count: {len(ae):,}",
            f"- Share with a count from 240 to 250: {ae.between(240, 250).mean():.1%}",
            f"- 1st to 99th percentile of the count: {ae.quantile(0.01):.0f} to {ae.quantile(0.99):.0f}",
            "- The count is set by the threshold rule, not by the signal, so it cannot gate anything.",
            "- The gate below is a substitute built on vibration size (total_std)."]
    out += ["", "## Replay of unmodified messages",
            "Escalation = share of messages the gate sends to the Isolation Forest.",
            "'IF alarms blocked' = share of messages the Isolation Forest alone would alarm "
            "that the gate keeps closed.", ""]
    out += ["| Gate rule | Split | Escalated | IF alone alarms | End-to-end alarms | IF alarms blocked by gate |",
            "|---|---|---:|---:|---:|---:|"]
    for name, thr in gates.items():
        for s in ("train", "tune", "test"):
            m = (split == s).to_numpy()
            open_ = total[m] > thr
            if_alarm = base_score[m] > if_threshold
            blocked = (if_alarm & ~open_).sum() / max(if_alarm.sum(), 1)
            out.append(f"| {name} | {s} | {open_.mean():.1%} | {if_alarm.mean():.2%} | "
                       f"{(open_ & if_alarm).mean():.2%} | {blocked:.1%} ({int((if_alarm & ~open_).sum())} "
                       f"of {int(if_alarm.sum())}) |")

    # --- Response to artificial amplitude increase on TEST messages --------------------
    test = (split == "test").to_numpy()
    groups = {"test messages, not very low state": test & ~very_low,
              "test messages, very low state": test & very_low}

    def response(thr_gate: float, mask: np.ndarray, k: float) -> tuple:
        x = scale_amplitude(features[mask], k)
        s = score(x)
        gate_open = x["total_std"].to_numpy() > thr_gate
        if_alarm = s > if_threshold
        return gate_open.mean(), if_alarm.mean(), (gate_open & if_alarm).mean()

    test_calm = features.loc[(split == "test").to_numpy() & ~very_low]
    train_f = features[split == "train"]
    check = STD_COLUMNS + ENERGY_COLUMNS
    out += ["", "## Why the response is weak: how wide the training windows are",
            f"- Training total_std: median {train_f['total_std'].median():.3f} g, "
            f"99th percentile {np.percentile(train_f['total_std'], 99):.3f} g, "
            f"maximum {train_f['total_std'].max():.3f} g",
            f"- Share of training windows with total_std above 0.1 g: "
            f"{(train_f['total_std'] > 0.1).mean():.1%}",
            f"- Test windows outside the very low state: median total_std "
            f"{test_calm['total_std'].median():.4f} g"]
    for k in (3.0, 10.0):
        beyond = (scale_amplitude(test_calm, k)[check] > train_f[check].max()).any(axis=1).mean()
        out.append(f"- At k = {k:g}, share of those windows beyond the training maximum in any "
                   f"std or energy feature: {beyond:.1%}")
    out += ["", f"## Response to amplitude scaling k (main gate: {main_name})",
            "Share of base windows detected. k = 1 is the unmodified false-alarm rate.", ""]
    for gname, mask in groups.items():
        out += [f"### {gname} (n = {int(mask.sum()):,})", "",
                "| k | Gate opens | IF alone alarms | End-to-end alarms |", "|---:|---:|---:|---:|"]
        for k in SCALES:
            g, i, e = response(gates[main_name], mask, k)
            out.append(f"| {k} | {g:.1%} | {i:.1%} | {e:.1%} |")
        out.append("")

    out += ["## Sensitivity to the gate rule (end-to-end alarms, test messages not in the very low state)",
            "", "| Gate rule | " + " | ".join(f"k = {k}" for k in SENSITIVITY_SCALES) + " |",
            "|---|" + "---:|" * len(SENSITIVITY_SCALES)]
    mask = groups["test messages, not very low state"]
    for name, thr in gates.items():
        cells = [f"{response(thr, mask, k)[2]:.1%}" for k in SENSITIVITY_SCALES]
        out.append(f"| {name} | " + " | ".join(cells) + " |")

    out += ["", "## Settings", "```json",
            json.dumps({"seeds": list(SEEDS), "if_threshold_percentile": IF_THRESHOLD_PERCENTILE,
                        "gate_percentile": GATE_PERCENTILE, "scales": list(SCALES)}, indent=2),
            "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
