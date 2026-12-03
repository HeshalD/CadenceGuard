"""Step 2: Isolation Forest on vibration features (no labels are used).

Design (all fixed BEFORE looking at any result; see the choices list below):
  * Input     : the model table from cleaning v2 (31 vibration features).
  * Train     : rows of the 'train' split only.
  * Settings  : scikit-learn defaults (100 trees, max_samples 'auto' = 256).
                Nothing is tuned, because there are no labels to tune against.
  * Seeds     : 5 random seeds; the score used is the mean over seeds.
  * Threshold : the 99th percentile of the 'tune' scores. By construction about 1%
                of tune messages alarm. The 'test' alarm rate is then honest.
  * No scaling: trees split on one feature at a time, so scale does not matter.

What this can and cannot show: the data are presumed normal, not confirmed normal.
The model learns what the training days look like. A high alarm rate on other days
means "different from the training days", not "faulty".
"""
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from paths import FLAGGED, MODEL_TABLE, RESULTS, SCORES_FILE

SEEDS = (0, 1, 2, 3, 4)
THRESHOLD_PERCENTILE = 99.0
OTHER_PERCENTILES = (95.0, 99.9)


def read_time_table(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, keep_default_na=False, na_values=[""])
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    return df


def main() -> None:
    table = read_time_table(MODEL_TABLE)
    flagged = read_time_table(FLAGGED)
    features = [c for c in table.columns if c != "split"]
    split = table["split"].astype(str)
    assert set(split.unique()) == {"train", "tune", "test"}
    x = table[features].to_numpy()

    # Each seed gives one forest. A higher score means more unusual.
    scores = np.zeros((len(SEEDS), len(table)))
    for i, seed in enumerate(SEEDS):
        forest = IsolationForest(random_state=seed)
        forest.fit(x[(split == "train").to_numpy()])
        scores[i] = -forest.score_samples(x)
    mean_score = scores.mean(axis=0)

    is_tune = (split == "tune").to_numpy()
    is_train = (split == "train").to_numpy()
    is_test = (split == "test").to_numpy()

    # Groups for reporting only. They are NOT used by the model.
    state = np.where(flagged.loc[table.index, "vib_review_low"], "very low vibration", "other")
    spiky = flagged.loc[table.index, "vib_review_spike"].to_numpy()

    def alarm_table(percentile: float) -> list:
        threshold = np.percentile(mean_score[is_tune], percentile)
        lines = [f"Threshold = {percentile}th percentile of tune scores = {threshold:.4f}", "",
                 "| Group | Messages | Alarm rate |", "|---|---:|---:|"]
        for name in ("train", "tune", "test"):
            mask = (split == name).to_numpy()
            lines.append(f"| {name} | {mask.sum():,} | {(mean_score[mask] > threshold).mean():.1%} |")
        for name in ("train", "tune", "test"):
            for label in ("other", "very low vibration"):
                mask = (split == name).to_numpy() & (state == label)
                if mask.sum():
                    lines.append(f"| {name}, {label} | {mask.sum():,} | "
                                 f"{(mean_score[mask] > threshold).mean():.1%} |")
        for name in ("train", "tune", "test"):
            mask = (split == name).to_numpy() & spiky
            if mask.sum():
                lines.append(f"| {name}, spiky | {mask.sum():,} | "
                             f"{(mean_score[mask] > threshold).mean():.1%} |")
        return lines

    # Seed-to-seed spread of the test alarm rate (each seed has its own threshold).
    per_seed = []
    for i in range(len(SEEDS)):
        t = np.percentile(scores[i][is_tune], THRESHOLD_PERCENTILE)
        per_seed.append((scores[i][is_test] > t).mean())

    # Daily alarm rate, to see the pattern over time (local days).
    local_day = (table.index + pd.Timedelta(hours=5.5)).date
    threshold = np.percentile(mean_score[is_tune], THRESHOLD_PERCENTILE)
    daily = (pd.DataFrame({"day": local_day, "split": split.to_numpy(),
                           "alarm": mean_score > threshold,
                           "very_low": state == "very low vibration"})
             .groupby("day").agg(split=("split", "first"), messages=("alarm", "size"),
                                 alarm_rate=("alarm", "mean"), very_low_share=("very_low", "mean")))

    out = ["# Step 2: Isolation Forest on vibration features", "",
           "Presumed-normal data only. No labels. A high alarm rate means 'different from",
           "the training days', not 'faulty'.", "",
           f"- Features: {len(features)}",
           f"- Training messages: {int(is_train.sum()):,}",
           f"- Seeds: {list(SEEDS)} (scores averaged)",
           f"- Test alarm rate per seed at the {THRESHOLD_PERCENTILE}th percentile threshold: "
           f"{min(per_seed):.1%} to {max(per_seed):.1%}", "",
           "## Alarm rates (main threshold)", *alarm_table(THRESHOLD_PERCENTILE), "",
           "## Sensitivity to the threshold percentile"]
    for p in OTHER_PERCENTILES:
        out += ["", *alarm_table(p)]
    out += ["", "## Alarm rate per day (main threshold)", "",
            "| Day | Split | Messages | Alarm rate | Very low vibration share |",
            "|---|---|---:|---:|---:|"]
    out += [f"| {d} | {r.split} | {r.messages:,} | {r.alarm_rate:.1%} | {r.very_low_share:.0%} |"
            for d, r in daily.iterrows()]
    out += ["", "## Settings", "```json",
            json.dumps({"seeds": list(SEEDS), "threshold_percentile": THRESHOLD_PERCENTILE,
                        "isolation_forest": "scikit-learn defaults",
                        "features": features}, indent=2), "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")

    pd.DataFrame({"split": split, "score": mean_score}, index=table.index).to_csv(SCORES_FILE)
    print("\n".join(out[: out.index("## Sensitivity to the threshold percentile")]))
    print(f"Saved {RESULTS / 'summary.md'}")


if __name__ == "__main__":
    main()
