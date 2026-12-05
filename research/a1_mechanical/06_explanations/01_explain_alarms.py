"""Step 4c: LIME explanations of Isolation Forest alarms (Tier 2, run at the gateway).

Question: when the Isolation Forest alarms on a window, can LIME say WHICH features made
the window look unusual, and can we trust that statement?

What is tested (four checks, each with a stated reference):
  1. Description : which features LIME names most often as the reasons for the 134 alarms.
  2. Fidelity    : how well LIME's local linear model follows the forest near each window
                   (LIME's own R squared).
  3. Stability   : does LIME name the same reasons when only its random seed changes?
  4. Known cause : windows whose ONLY change is an exact amplitude scaling (step 3). The
                   scaling changes std and band-energy features and leaves skewness and
                   kurtosis unchanged. If LIME names changed features, that agrees with the
                   known cause. The chance level is computed by arithmetic.
  5. Agreement   : do LIME's reasons agree with a second, simpler method (occlusion: replace
                   one feature by its training median and see how much the score falls)?

What this cannot show: that a reason names a physical fault. The features are summaries of
the signal. LIME explains the MODEL's score, not the pump. No real fault is in the data.

Declared choices (status D, fixed before the results):
  * Explained quantity : the anomaly score of the five-forest mean (as step 2), higher = more
                         unusual. LIME runs in regression mode on that score.
  * LIME settings      : the library defaults (quartile discretisation, 5,000 samples, kernel
                         width default), trained on the training split, random_state = 0 for the
                         main explanation. All 22 feature weights are requested.
  * A "reason"         : one of the three features with the largest POSITIVE weight (it pushes
                         the score up). Fewer than three if fewer weights are positive.
  * Windows explained  : every Isolation Forest alarm in train, tune and test (score above the
                         step 2 threshold, the 99th percentile of the tune scores).
  * Stability subset   : 40 alarms drawn with a fixed seed, 10 LIME seeds each.
Scoring uses the compact exported forests of step 4b (they reproduce scikit-learn's scores to
1e-13; checked again at the start of this script).
"""
import json
import math
from importlib.metadata import version as pkg_version
import platform
import time
from itertools import combinations

import lime
import lime.lime_tabular as lime_tabular
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest

from paths import FLAGGED, MODEL_TABLE, RESULTS

SEEDS = (0, 1, 2, 3, 4)
THRESHOLD_PERCENTILE = 99.0
N_REASONS = 3
LIME_SAMPLES = 5000
STABILITY_WINDOWS = 40
STABILITY_SEEDS = tuple(range(10))
KNOWN_CAUSE_SCALES = (3.0, 10.0)
EULER_GAMMA = 0.5772156649

STD_COLUMNS = ["std_min", "std_mid", "std_max", "total_std"]
ENERGY_COLUMNS = ["band_low_energy_min", "band_low_energy_mid", "band_low_energy_max",
                  "band_mid_energy_min", "band_mid_energy_mid", "band_mid_energy_max",
                  "band_high_energy_min", "band_high_energy_mid", "band_high_energy_max",
                  "total_band_low", "total_band_mid", "total_band_high"]


def read_time_table(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, keep_default_na=False, na_values=[""])
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    return df


# ---- compact forest scorer (same as step 4b; reproduces scikit-learn) -------------------------
def avg_path_length(n):
    n = np.asarray(n, dtype=float)
    out = np.zeros_like(n)
    out[n == 2] = 1.0
    big = n > 2
    out[big] = 2.0 * (np.log(n[big] - 1.0) + EULER_GAMMA) - 2.0 * (n[big] - 1.0) / n[big]
    return out


def node_depths(left, right):
    depth = np.zeros(len(left), dtype=np.int64)
    stack = [0]
    while stack:
        i = stack.pop()
        for child in (left[i], right[i]):
            if child != -1:
                depth[child] = depth[i] + 1
                stack.append(child)
    return depth


def export_forest(forest):
    trees = []
    for est, cols in zip(forest.estimators_, forest.estimators_features_):
        t = est.tree_
        leaf = t.children_left == -1
        feature = np.where(leaf, -1, np.asarray(cols)[np.maximum(t.feature, 0)])
        depth = node_depths(t.children_left, t.children_right)
        trees.append({"feature": feature.astype(np.int64), "threshold": t.threshold.copy(),
                      "left": t.children_left.copy(), "right": t.children_right.copy(),
                      "leaf_h": depth + avg_path_length(t.n_node_samples), "leaf": leaf})
    return {"trees": trees, "c_max": float(avg_path_length([forest.max_samples_])[0])}


def score_export(model, x):
    x32 = np.asarray(x).astype(np.float32)
    n = x32.shape[0]
    total_h = np.zeros(n)
    for t in model["trees"]:
        node = np.zeros(n, dtype=np.int64)
        active = ~t["leaf"][node]
        while active.any():
            idx = np.where(active)[0]
            nd = node[idx]
            go_left = x32[idx, t["feature"][nd]] <= t["threshold"][nd]
            node[idx] = np.where(go_left, t["left"][nd], t["right"][nd])
            active = ~t["leaf"][node]
        total_h += t["leaf_h"][node]
    return 2.0 ** (-(total_h / len(model["trees"])) / model["c_max"])


def scale_amplitude(features: pd.DataFrame, k: float) -> pd.DataFrame:
    out = features.copy()
    out[STD_COLUMNS] = out[STD_COLUMNS] * k
    out[ENERGY_COLUMNS] = out[ENERGY_COLUMNS] * k ** 2
    return out


def top_reasons(weights: np.ndarray, n: int = N_REASONS) -> list:
    order = np.argsort(-weights)
    return [int(i) for i in order[:n] if weights[i] > 0]


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else 1.0


def main() -> None:
    table = read_time_table(MODEL_TABLE)
    flagged = read_time_table(FLAGGED)
    split = table["split"].astype(str).to_numpy()
    features = [c for c in table.columns if c != "split"]
    x = table[features].to_numpy()
    x_train = x[split == "train"]
    very_low = flagged.loc[table.index, "vib_review_low"].to_numpy()

    forests = [IsolationForest(random_state=s).fit(x_train) for s in SEEDS]
    models = [export_forest(f) for f in forests]

    def score_fn(rows) -> np.ndarray:
        return np.mean([score_export(m, rows) for m in models], axis=0)

    sk = np.mean([-f.score_samples(x[:2000]) for f in forests], axis=0)
    assert np.abs(sk - score_fn(x[:2000])).max() < 1e-9, "exported forests do not match scikit-learn"

    scores = score_fn(x)
    threshold = float(np.percentile(scores[split == "tune"], THRESHOLD_PERCENTILE))
    alarm = scores > threshold
    alarm_idx = np.where(alarm)[0]
    counts = {s: int((alarm & (split == s)).sum()) for s in ("train", "tune", "test")}

    explainer_args = dict(training_data=x_train, feature_names=features, mode="regression",
                          discretize_continuous=True)

    def explain(row: np.ndarray, seed: int):
        ex = lime_tabular.LimeTabularExplainer(random_state=seed, **explainer_args)
        e = ex.explain_instance(row, score_fn, num_features=len(features), num_samples=LIME_SAMPLES)
        w = np.zeros(len(features))
        for j, wt in e.as_map()[1]:
            w[int(j)] = wt
        return w, float(e.score)

    # one explainer per seed is slow; build once for the main explanation
    main_explainer = lime_tabular.LimeTabularExplainer(random_state=0, **explainer_args)

    def explain_main(row: np.ndarray):
        e = main_explainer.explain_instance(row, score_fn, num_features=len(features),
                                            num_samples=LIME_SAMPLES)
        w = np.zeros(len(features))
        for j, wt in e.as_map()[1]:
            w[int(j)] = wt
        return w, float(e.score)

    # ---- 1 and 2: explain every alarm --------------------------------------------------------
    weights, r2, secs = [], [], []
    for i in alarm_idx:
        t0 = time.perf_counter()
        w, r = explain_main(x[i])
        secs.append(time.perf_counter() - t0)
        weights.append(w)
        r2.append(r)
    weights = np.array(weights)
    r2 = np.array(r2)
    reasons = [top_reasons(w) for w in weights]

    freq = np.zeros(len(features))
    for rs in reasons:
        for j in rs:
            freq[j] += 1
    freq_test = np.zeros(len(features))
    for rs, i in zip(reasons, alarm_idx):
        if split[i] == "test":
            for j in rs:
                freq_test[j] += 1

    # ---- 3: stability across LIME seeds ---------------------------------------------------------
    rng = np.random.default_rng(0)
    subset = rng.choice(len(alarm_idx), size=min(STABILITY_WINDOWS, len(alarm_idx)), replace=False)
    jac, top1_agree = [], []
    for s in subset:
        sets, tops = [], []
        for seed in STABILITY_SEEDS:
            w, _ = explain(x[alarm_idx[s]], seed)
            rs = top_reasons(w)
            sets.append(set(rs))
            tops.append(rs[0] if rs else -1)
        jac.append(np.mean([jaccard(a, b) for a, b in combinations(sets, 2)]))
        top1_agree.append(max(tops.count(t) for t in set(tops)) / len(tops))
    jac, top1_agree = np.array(jac), np.array(top1_agree)

    # ---- 4: known cause -------------------------------------------------------------------------
    changed = [features.index(c) for c in STD_COLUMNS + ENERGY_COLUMNS]
    n_f, n_ch = len(features), len(changed)
    chance_all3 = math.comb(n_ch, 3) / math.comb(n_f, 3)
    chance_top1 = n_ch / n_f
    base = (split == "test") & ~very_low
    base_idx = np.where(base)[0]
    base_alarm = alarm[base_idx]
    known = []
    for k in KNOWN_CAUSE_SCALES:
        scaled = scale_amplitude(table.iloc[base_idx][features], k).to_numpy()
        sc = score_fn(scaled)
        new = (sc > threshold) & ~base_alarm
        hits_all3 = hits_top1 = 0
        for j in np.where(new)[0]:
            rs = top_reasons(explain_main(scaled[j])[0])
            hits_all3 += int(len(rs) == 3 and all(r in changed for r in rs))
            hits_top1 += int(len(rs) > 0 and rs[0] in changed)
        known.append((k, int(new.sum()), hits_all3, hits_top1))

    # ---- 5: agreement with occlusion --------------------------------------------------------------
    medians = np.median(x_train, axis=0)
    overlap, top1_same = [], []
    for i, rs in zip(alarm_idx, reasons):
        occluded = np.repeat(x[i:i + 1], len(features), axis=0)
        for j in range(len(features)):
            occluded[j, j] = medians[j]
        drop = scores[i] - score_fn(occluded)
        occ = top_reasons(drop)
        overlap.append(len(set(rs) & set(occ)) / N_REASONS)
        top1_same.append(bool(rs) and bool(occ) and rs[0] == occ[0])
    chance_overlap = N_REASONS / len(features)
    chance_top1_occ = 1 / len(features)

    # ---- readable table for the test alarms ----------------------------------------------------------
    train_sorted = np.sort(x_train, axis=0)

    def pct(j: int, v: float) -> float:
        return float(np.searchsorted(train_sorted[:, j], v) / len(train_sorted))

    local = (table.index + pd.Timedelta(hours=5.5))

    out = ["# Step 4c: LIME explanations of Isolation Forest alarms", "",
           "LIME explains the model's score. It does not say what is wrong with the pump.", "",
           "## Environment",
           f"- Platform: {platform.platform()}",
           f"- Python {platform.python_version()}, numpy {np.__version__}, scikit-learn {sklearn.__version__}, "
           f"lime {pkg_version('lime')}",
           f"- Isolation Forest threshold (99th percentile of tune scores): {threshold:.4f}",
           f"- Alarms explained: train {counts['train']}, tune {counts['tune']}, test {counts['test']} "
           f"(total {len(alarm_idx)})", "",
           "## 1. Reasons named most often (top 3 features by positive weight)", "",
           "| Feature | Alarms naming it (all splits) | Share | Test alarms naming it |", "|---|---:|---:|---:|"]
    for j in np.argsort(-freq)[:10]:
        if freq[j] == 0:
            continue
        out.append(f"| {features[j]} | {int(freq[j])} | {freq[j] / len(alarm_idx):.0%} | {int(freq_test[j])} |")
    common = {features.index(c) for c in ("band_high_energy_min", "band_high_energy_mid", "band_high_energy_max")}
    same_as_common = np.mean([set(r) == common for r in reasons])
    out += ["", f"Alarms with fewer than 3 positive weights: {sum(len(r) < N_REASONS for r in reasons)}",
            f"Alarms whose three reasons are exactly band_high_energy min, mid and max (a fixed answer that ignores the window): {same_as_common:.0%}", "",
            "## 2. Fidelity: R squared of LIME's local linear model", "",
            "| Statistic | Value |", "|---|---:|",
            f"| Median | {np.median(r2):.2f} |", f"| 10th percentile | {np.percentile(r2, 10):.2f} |",
            f"| 90th percentile | {np.percentile(r2, 90):.2f} |",
            f"| Alarms with R squared below 0.5 | {(r2 < 0.5).mean():.0%} |", "",
            f"Time to explain one alarm on this computer: median {np.median(secs):.2f} s, "
            f"maximum {np.max(secs):.2f} s.", "",
            "## 3. Stability: same window, 10 different LIME seeds", "",
            f"({len(subset)} alarms drawn with a fixed seed)", "",
            "| Statistic | Value |", "|---|---:|",
            f"| Mean overlap of the reason sets (Jaccard), median over windows | {np.median(jac):.2f} |",
            f"| Same top reason in at least 8 of 10 seeds | {(top1_agree >= 0.8).mean():.0%} of windows |",
            f"| Same top reason in all 10 seeds | {(top1_agree == 1.0).mean():.0%} of windows |", "",
            "## 4. Known cause: exact amplitude scaling of test windows outside the very low state", "",
            f"Changed features: std ({len(STD_COLUMNS)}) and band energy ({len(ENERGY_COLUMNS)}) = {n_ch} of {n_f}. "
            f"Unchanged: skewness and kurtosis ({n_f - n_ch}).",
            f"Chance level by arithmetic: all three reasons among the changed features {chance_all3:.1%}; "
            f"top reason among the changed features {chance_top1:.1%}.",
            "Only windows that alarm after scaling and did not alarm before are explained.", "",
            "| k | Newly alarming windows | All 3 reasons are changed features | Top reason is a changed feature |",
            "|---:|---:|---:|---:|"]
    for k, n_new, a3, t1 in known:
        out.append(f"| {k:g} | {n_new} | " + (f"{a3 / n_new:.0%} ({a3})" if n_new else "none") + " | "
                   + (f"{t1 / n_new:.0%} ({t1})" if n_new else "none") + " |")
    out += ["", "## 5. Agreement with occlusion (replace one feature by its training median)", "",
            "| Statistic | Value | Chance level |", "|---|---:|---:|",
            f"| Mean overlap of the top 3 reasons | {np.mean(overlap):.0%} | {chance_overlap:.0%} |",
            f"| Same top reason | {np.mean(top1_same):.0%} | {chance_top1_occ:.0%} |", "",
            "## Test alarms in words", "",
            "Percentile = where the window's value falls among the training windows (100% = the largest).", "",
            "| Time (UTC+05:30) | Score | Reasons (feature = value, training percentile) |", "|---|---:|---|"]
    for i, rs in zip(alarm_idx, reasons):
        if split[i] != "test":
            continue
        text = "; ".join(f"{features[j]} = {x[i, j]:.4g} ({pct(j, x[i, j]):.0%})" for j in rs) or "no positive weight"
        out.append(f"| {local[i]:%Y-%m-%d %H:%M} | {scores[i]:.3f} | {text} |")
    out += ["", "## Settings", "```json",
            json.dumps({"seeds": list(SEEDS), "threshold_percentile": THRESHOLD_PERCENTILE,
                        "lime_samples": LIME_SAMPLES, "n_reasons": N_REASONS,
                        "stability_windows": STABILITY_WINDOWS, "stability_seeds": list(STABILITY_SEEDS),
                        "known_cause_scales": list(KNOWN_CAUSE_SCALES), "features": features}, indent=2),
            "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")

    rows = pd.DataFrame({"time_utc": table.index[alarm_idx].astype(str), "split": split[alarm_idx],
                         "score": scores[alarm_idx], "lime_r2": r2,
                         "reasons": [";".join(features[j] for j in rs) for rs in reasons]})
    rows.to_csv(RESULTS / "alarm_explanations.csv", index=False)
    print("\n".join(out))


if __name__ == "__main__":
    main()
