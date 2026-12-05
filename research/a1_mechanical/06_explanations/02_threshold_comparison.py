"""Step 4d: is the Isolation Forest more than a one-feature threshold?

Question: step 4c named the high-band energy features in most alarms. If a plain threshold on
one feature raises almost the same alarms as the Isolation Forest, the forest adds little
over that threshold on this data.

Method (declared before the result, status D):
  * Isolation Forest alarms: exactly as step 2 (five seeds, mean score, threshold = 99th
    percentile of the tune scores).
  * One-feature rule: for each of the 22 features, alarm when the value is above the 99th
    percentile of that feature on the tune split. This is the same rule that sets the
    Isolation Forest threshold, so on tune both methods alarm on about 1% of windows.
  * Overlap per split: windows alarmed by both, by the forest only, by the threshold only.
  * Rank agreement: Spearman correlation between the forest score and the feature value, per split.
  * The five features with the largest overlap on train and tune are listed. Test is not used
    to choose them.
No fault is in the data: overlap says how similar two rules are, not which one is right.
"""
import platform

import numpy as np
import pandas as pd
import sklearn
from scipy.stats import spearmanr
from sklearn.ensemble import IsolationForest

from paths import MODEL_TABLE, RESULTS
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("explain", pathlib.Path(__file__).with_name("01_explain_alarms.py"))
explain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(explain)

SPLITS = ("train", "tune", "test")
THRESHOLD_PERCENTILE = 99.0


def main() -> None:
    table = explain.read_time_table(MODEL_TABLE)
    split = table["split"].astype(str).to_numpy()
    features = [c for c in table.columns if c != "split"]
    x = table[features].to_numpy()
    x_train = x[split == "train"]
    models = [explain.export_forest(IsolationForest(random_state=s).fit(x_train)) for s in explain.SEEDS]
    scores = np.mean([explain.score_export(m, x) for m in models], axis=0)
    threshold = float(np.percentile(scores[split == "tune"], THRESHOLD_PERCENTILE))
    forest = scores > threshold

    rows = []
    for j, name in enumerate(features):
        t = np.percentile(x[split == "tune", j], THRESHOLD_PERCENTILE)
        rule = x[:, j] > t
        rec = {"feature": name, "threshold": t}
        for s in SPLITS:
            m = split == s
            both = int((forest & rule & m).sum())
            rec[f"{s}_rule"] = int((rule & m).sum())
            rec[f"{s}_both"] = both
            rec[f"{s}_forest_only"] = int((forest & ~rule & m).sum())
            rec[f"{s}_rule_only"] = int((rule & ~forest & m).sum())
            rec[f"{s}_rho"] = float(spearmanr(scores[m], x[m, j])[0])
        rec["train_tune_both"] = rec["train_both"] + rec["tune_both"]
        rows.append(rec)
    res = pd.DataFrame(rows).sort_values("train_tune_both", ascending=False)
    n_forest = {s: int((forest & (split == s)).sum()) for s in SPLITS}

    out = ["# Step 4d: Isolation Forest compared with one-feature thresholds", "",
           "## Environment",
           f"- Python {platform.python_version()}, numpy {np.__version__}, scikit-learn {sklearn.__version__}",
           f"- Isolation Forest threshold {threshold:.4f}; forest alarms: train {n_forest['train']}, tune {n_forest['tune']}, test {n_forest['test']}",
           "- One-feature rule: value above the 99th percentile of that feature on the tune split", "",
           "## Top 5 features by overlap on train + tune (chosen without test)", "",
           "| Feature | Split | Forest alarms | Rule alarms | Both | Forest only | Rule only | Spearman rho |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _, r in res.head(5).iterrows():
        for s in SPLITS:
            out.append(f"| {r['feature']} | {s} | {n_forest[s]} | {int(r[s + '_rule'])} | {int(r[s + '_both'])} | "
                       f"{int(r[s + '_forest_only'])} | {int(r[s + '_rule_only'])} | {r[s + '_rho']:.2f} |")
    best = res.iloc[0]["feature"]
    j = features.index(best)
    only = forest & ~(x[:, j] > res.iloc[0]["threshold"])
    train_sorted = np.sort(x_train, axis=0)
    out += ["", f"## Alarms the forest raises that the best single rule ({best}) misses", ""]
    if only.any():
        pc = np.array([[np.searchsorted(train_sorted[:, k], x[i, k]) / len(train_sorted) for k in range(len(features))]
                       for i in np.where(only)[0]])
        top = pd.DataFrame({"feature": features, "median_training_percentile": np.median(pc, axis=0)})
        top = top.sort_values("median_training_percentile", ascending=False).head(5)
        out += [f"Count: {int(only.sum())} windows (train {int((only & (split == 'train')).sum())}, "
                f"tune {int((only & (split == 'tune')).sum())}, test {int((only & (split == 'test')).sum())}).",
                "Five features with the highest median training percentile in these windows:", "",
                "| Feature | Median training percentile |", "|---|---:|"]
        out += [f"| {r.feature} | {r.median_training_percentile:.0%} |" for r in top.itertuples()]
    else:
        out.append("None.")
    energy = [c for c in features if "energy" in c]
    rho = pd.DataFrame(x[:, [features.index(c) for c in energy]], columns=energy).corr(method="spearman").to_numpy()
    pairs = rho[np.triu_indices(len(energy), k=1)]
    in_all = np.mean([all(x[i, features.index(c)] > np.percentile(x[split == "tune", features.index(c)], THRESHOLD_PERCENTILE)
                          for c in ("total_band_low", "total_band_mid", "total_band_high")) for i in np.where(forest)[0]])
    out += ["", "## How alike are the band-energy features?", "",
            f"Spearman correlation between the {len(energy)} band-energy features over all windows: "
            f"median {np.median(pairs):.2f}, lowest {pairs.min():.2f}, highest {pairs.max():.2f}.",
            f"Forest alarms with total_band_low, total_band_mid and total_band_high all above their tune 99th percentile: {in_all:.0%}.", ""]
    out += ["", "## All 22 features, test split", "",
            "| Feature | Rule alarms | Both | Forest only | Rule only |", "|---|---:|---:|---:|---:|"]
    for _, r in res.sort_values("test_both", ascending=False).iterrows():
        out.append(f"| {r['feature']} | {int(r['test_rule'])} | {int(r['test_both'])} | "
                   f"{int(r['test_forest_only'])} | {int(r['test_rule_only'])} |")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "threshold_comparison.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    res.to_csv(RESULTS / "threshold_comparison.csv", index=False)
    print("\n".join(out))


if __name__ == "__main__":
    main()
