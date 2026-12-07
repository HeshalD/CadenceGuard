"""Phase B (offline slice): how stable is the training baseline from day to day?

Phase B of the plan is "healthy-baseline collection, then train the Isolation Forest on healthy-only
data". We have no pump log, so no day can be called healthy, and no new data can be collected here.
What can be checked on the exported data is how much one day differs from another INSIDE the same
sensor regime (R2 of step 2b, the only regime with a model), because a baseline made of days that
differ from each other is a weak baseline whatever the pump state.

Data: the 22-feature model table (16,693 messages that passed the vibration checks). Regimes use the
limits of step 2b (training days only). Days are local days (UTC+05:30).
Days used for the stability questions: TRAIN AND TUNE days only. Test days are not used in Q1 to Q3.
Q4 reports the test alarm rate for each training set, as step 2b did, only to describe it; no setting
is chosen from it.

Questions, each with its reference:
  Q1 Regime mix per day. Reference: counts.
  Q2 Within R2, how far apart are two days? Measure: for each of the 22 features, the mean absolute
     difference between the two days' quantile functions, in percentile points of the pooled R2
     distribution of those days, averaged over the 22 features (0 = identical distributions).
     Reference A: the same measure between two RANDOM halves of one day (sampling noise only).
     Reference B: between the first and the second half of one day in time (adds slow drift in a day).
  Q3 Does a forest trained on other days score a held-out day higher than it scores held-out messages
     picked at random? Held-out share above the 95th percentile of the training scores; days against
     random hold-outs of the same size. Reference: random hold-out (no day effect).
  Q4 Learning curve: forests trained on every subset of the training days that have at least
     MIN_DAYS_CURVE R2 messages; threshold = 99th percentile of R2 tune scores (as step 2b);
     test alarm rate.

What this cannot show: which day is healthy, or whether a day-to-day difference is a pump change, a
change of load, a change of mounting or a sensor change. The export has no pump log.
"""
import itertools
import json
import platform
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest

from paths import MODEL_TABLE, REGIMES_SUMMARY, RESULTS

SEEDS = (0, 1, 2, 3, 4)               # as step 2
THRESHOLD_PERCENTILE = 99.0           # as step 2b
REGIME = 2                            # the only regime with a model in step 2b
MIN_DAYS_DISTANCE = 100               # R2 messages a day needs for Q2 and Q3 (each half then has >= 50)
MIN_DAYS_CURVE = 50                   # R2 training messages a day needs for the learning curve
N_RANDOM_HALVES = 20
N_RANDOM_HOLDOUTS = 10
HOLDOUT_QUANTILE = 95.0
RNG_SEED = 0
GRID = (np.arange(100) + 0.5) / 100.0
UTC_OFFSET = pd.Timedelta(hours=5.5)


def load():
    m = pd.read_csv(MODEL_TABLE, index_col=0, keep_default_na=False, na_values=[""])
    m.index = pd.to_datetime(m.index, format="ISO8601", utc=True)
    cfg = json.loads(re.search(r"```json\n(.*?)```", REGIMES_SUMMARY.read_text(encoding="utf-8"), re.S).group(1))
    m["regime"] = np.digitize(m["std_max"].to_numpy(), cfg["regime_limits_g"])
    m["day"] = [d.strftime("%m-%d") for d in (m.index + UTC_OFFSET)]
    feats = [c for c in m.columns if c not in ("split", "regime", "day")]
    return m, feats, cfg


def fit_forests(x):
    return [IsolationForest(random_state=s).fit(x) for s in SEEDS]


def score(forests, x):
    return np.mean([-f.score_samples(x) for f in forests], axis=0)


def percentile_points(pool: np.ndarray) -> np.ndarray:
    """Pooled empirical percentile (0..1) of every value, per column (ties get the average rank)."""
    out = np.empty_like(pool, dtype=float)
    n = len(pool)
    for j in range(pool.shape[1]):
        order = pool[:, j].argsort(kind="mergesort")
        ranks = np.empty(n)
        ranks[order] = np.arange(n)
        # average rank for ties
        _, inv, cnt = np.unique(pool[:, j], return_inverse=True, return_counts=True)
        first = np.cumsum(cnt) - cnt
        avg = first + (cnt - 1) / 2.0
        out[:, j] = (avg[inv] + 0.5) / n
    return out


def day_distance(ua: np.ndarray, ub: np.ndarray) -> float:
    """Mean over features of the mean |quantile difference|, in percentile points (0 to 100)."""
    qa = np.quantile(ua, GRID, axis=0)
    qb = np.quantile(ub, GRID, axis=0)
    return float(np.abs(qa - qb).mean() * 100.0)


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    m, feats, cfg = load()
    split = m["split"].astype(str)
    r2 = m[m["regime"] == REGIME]
    rng = np.random.default_rng(RNG_SEED)
    out = ["# Phase B (offline slice): stability of the training baseline", "",
           "Regimes describe the sensor readings. They are NOT pump states (no pump log exists). Days are local days (UTC+05:30).", "",
           "## Environment",
           f"- Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}, scikit-learn {sklearn.__version__}",
           f"- Isolation Forest defaults, seeds {list(SEEDS)}, score = mean of -score_samples over the seeds; {len(feats)} features; regime limits (g) {[round(v, 4) for v in cfg['regime_limits_g']]}", ""]

    # ---- Q1 regime mix per day -------------------------------------------------------------------------
    comp = pd.crosstab([m["split"], m["day"]], m["regime"]).rename(columns=lambda r: f"R{r}")
    comp["total"] = comp.sum(axis=1)
    comp["R2 share"] = comp["R2"] / comp["total"]
    order = {"train": 0, "tune": 1, "test": 2}
    comp = comp.reset_index()
    comp["o"] = comp["split"].map(order)
    comp = comp.sort_values(["o", "day"]).drop(columns="o").reset_index(drop=True)
    comp.to_csv(RESULTS / "day_regime_composition.csv", index=False)
    out += ["## Q1. Regime mix per day (passed messages)", "",
            "| Split | Day | R0 | R1 | R2 | R3 | Total | R2 share |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _, r in comp.iterrows():
        out.append(f"| {r['split']} | {r['day']} | {r['R0']} | {r['R1']} | {r['R2']} | {r['R3']} | {r['total']} | {r['R2 share']:.1%} |")
    tr = comp[comp["split"] == "train"]
    out += ["", f"Training days with R2 messages: {int((tr['R2'] > 0).sum())}; with at least {MIN_DAYS_CURVE} R2 messages: {int((tr['R2'] >= MIN_DAYS_CURVE).sum())}. "
            f"The largest training day in R2 holds {tr['R2'].max() / tr['R2'].sum():.1%} of all R2 training messages ({tr.loc[tr['R2'].idxmax(), 'day']}).", ""]

    # ---- Q2 day-to-day distance inside R2 --------------------------------------------------------------------
    dev = r2[r2["split"].isin(["train", "tune"])]
    counts = dev.groupby("day").size()
    days = sorted(counts[counts >= MIN_DAYS_DISTANCE].index)
    dsplit = {d: str(dev[dev["day"] == d]["split"].iloc[0]) for d in days}
    pool = dev[dev["day"].isin(days)]
    u = pd.DataFrame(percentile_points(pool[feats].to_numpy()), index=pool.index, columns=feats)
    u["day"] = pool["day"].to_numpy()
    byday = {d: u[u["day"] == d].drop(columns="day") for d in days}   # time-ordered already
    dm = pd.DataFrame(0.0, index=days, columns=days)
    for a, b in itertools.combinations(days, 2):
        dm.loc[a, b] = dm.loc[b, a] = day_distance(byday[a].to_numpy(), byday[b].to_numpy())
    dm.to_csv(RESULTS / "day_distance_matrix.csv")
    rand_half, time_half = {}, {}
    for d in days:
        x = byday[d].to_numpy()
        h = len(x) // 2
        time_half[d] = day_distance(x[:h], x[h:2 * h])
        vals = []
        for _ in range(N_RANDOM_HALVES):
            p = rng.permutation(len(x))
            vals.append(day_distance(x[p[:h]], x[p[h:2 * h]]))
        rand_half[d] = float(np.mean(vals))
    pairs = [(a, b, dm.loc[a, b]) for a, b in itertools.combinations(days, 2)]
    pv = np.array([p[2] for p in pairs])
    same = np.array([dsplit[a] == dsplit[b] for a, b, _ in pairs])
    both_train = np.array([dsplit[a] == "train" and dsplit[b] == "train" for a, b, _ in pairs])
    cross = np.array([dsplit[a] != dsplit[b] for a, b, _ in pairs])
    both_tune = np.array([dsplit[a] == "tune" and dsplit[b] == "tune" for a, b, _ in pairs])
    rh = np.array(list(rand_half.values()))
    th = np.array(list(time_half.values()))
    q = lambda v: f"{np.median(v):.1f} ({v.min():.1f} to {v.max():.1f})"
    out += ["## Q2. How far apart are two days inside R2?", "",
            f"Days with at least {MIN_DAYS_DISTANCE} R2 messages in the training and tune splits: " +
            ", ".join(f"{d} ({dsplit[d]}, n={counts[d]})" for d in days) + ".",
            "Measure: mean over the 22 features of the mean absolute difference between the two days' quantile functions, in percentile points of the pooled R2 distribution of these days (0 = identical).", "",
            "| Comparison | Pairs | Median (min to max), percentile points |", "|---|---:|---|",
            f"| Random halves of one day (sampling noise only, mean of {N_RANDOM_HALVES} draws per day) | {len(rh)} | {q(rh)} |",
            f"| First half against second half of one day (adds drift inside a day) | {len(th)} | {q(th)} |",
            f"| Two different days, both training | {int(both_train.sum())} | {q(pv[both_train])} |",
            f"| Two different days, both tune | {int(both_tune.sum())} | {q(pv[both_tune])} |",
            f"| One training day and one tune day | {int(cross.sum())} | {q(pv[cross])} |",
            f"| All pairs of different days | {len(pv)} | {q(pv)} |", "",
            "Per-day R2 summary (median, with 10th to 90th percentile), same days:", "",
            "| Day | Split | R2 messages | std_max (g) | total_band_low | total_band_mid | total_band_high | Random-half distance | Time-half distance |",
            "|---|---|---:|---|---|---|---|---:|---:|"]
    summ_rows = []
    for d in days:
        g = pool[pool["day"] == d]
        cell = lambda c: f"{g[c].median():.4g} ({g[c].quantile(.1):.3g} to {g[c].quantile(.9):.3g})"
        out.append(f"| {d} | {dsplit[d]} | {len(g)} | {cell('std_max')} | {cell('total_band_low')} | {cell('total_band_mid')} | {cell('total_band_high')} | {rand_half[d]:.1f} | {time_half[d]:.1f} |")
        summ_rows.append({"day": d, "split": dsplit[d], "n_r2": len(g), "std_max_median": g["std_max"].median(),
                          "total_band_low_median": g["total_band_low"].median(), "total_band_mid_median": g["total_band_mid"].median(),
                          "total_band_high_median": g["total_band_high"].median(), "random_half_distance": rand_half[d], "time_half_distance": time_half[d]})
    pd.DataFrame(summ_rows).to_csv(RESULTS / "r2_day_summary.csv", index=False)
    # which features differ most between days (training vs tune)
    ptrain = pool[pool["split"] == "train"]
    ptune = pool[pool["split"] == "tune"]
    u_tr = u.loc[ptrain.index, feats].to_numpy()
    u_tu = u.loc[ptune.index, feats].to_numpy()
    qa, qb = np.quantile(u_tr, GRID, axis=0), np.quantile(u_tu, GRID, axis=0)
    per_feat = pd.Series(np.abs(qa - qb).mean(axis=0) * 100.0, index=feats).sort_values(ascending=False)
    out += ["", "Training days (pooled) against tune days (pooled): features with the largest quantile distance (percentile points):", "",
            "| Feature | Distance |", "|---|---:|"] + [f"| {k} | {v:.1f} |" for k, v in per_feat.head(5).items()] + [""]

    # ---- Q3 leave one day out against random hold-out -------------------------------------------------------
    x_all = pool[feats].to_numpy()
    day_arr = pool["day"].to_numpy()
    lodo, rand_hold = {}, {}
    for d in days:
        held = day_arr == d
        fs = fit_forests(x_all[~held])
        thr = np.percentile(score(fs, x_all[~held]), HOLDOUT_QUANTILE)
        lodo[d] = float((score(fs, x_all[held]) > thr).mean())
        vals = []
        for _ in range(N_RANDOM_HOLDOUTS):
            idx = rng.choice(len(x_all), size=int(held.sum()), replace=False)
            mask = np.zeros(len(x_all), bool)
            mask[idx] = True
            fr = fit_forests(x_all[~mask])
            thr_r = np.percentile(score(fr, x_all[~mask]), HOLDOUT_QUANTILE)
            vals.append(float((score(fr, x_all[mask]) > thr_r).mean()))
        rand_hold[d] = vals
    out += ["## Q3. A forest trained on the other days, scored on a held-out day", "",
            f"Share of held-out messages scoring above the {HOLDOUT_QUANTILE:.0f}th percentile of the training scores (5% would be expected if the held-out messages looked like the training ones). "
            f"Random hold-out: the same number of messages picked at random from all of these days, {N_RANDOM_HOLDOUTS} draws. Training on the rest each time.", "",
            "| Held-out day | Split | Messages | Held-out day | Random hold-out, mean (min to max) |", "|---|---|---:|---:|---|"]
    lrows = []
    for d in days:
        rv = np.array(rand_hold[d])
        n = int((day_arr == d).sum())
        out.append(f"| {d} | {dsplit[d]} | {n} | {lodo[d]:.1%} | {rv.mean():.1%} ({rv.min():.1%} to {rv.max():.1%}) |")
        lrows.append({"day": d, "split": dsplit[d], "n": n, "heldout_day_share": lodo[d], "random_holdout_mean": rv.mean(),
                      "random_holdout_min": rv.min(), "random_holdout_max": rv.max()})
    pd.DataFrame(lrows).to_csv(RESULTS / "leave_one_day_out.csv", index=False)
    allr = np.concatenate([rand_hold[d] for d in days])
    out += ["", f"Across days: median held-out-day share {np.median(list(lodo.values())):.1%}; random hold-out median {np.median(allr):.1%} (all draws).", ""]

    # ---- Q4 learning curve over training days -----------------------------------------------------------------
    tr_r2 = r2[r2["split"] == "train"]
    tune_r2 = r2[r2["split"] == "tune"]
    test_r2 = r2[r2["split"] == "test"]
    cdays = sorted(tr_r2.groupby("day").size().loc[lambda s: s >= MIN_DAYS_CURVE].index)
    rows = []
    for k in range(1, len(cdays) + 1):
        for combo in itertools.combinations(cdays, k):
            xtr = tr_r2[tr_r2["day"].isin(combo)][feats].to_numpy()
            fs = fit_forests(xtr)
            thr = np.percentile(score(fs, tune_r2[feats].to_numpy()), THRESHOLD_PERCENTILE)
            rows.append({"k": k, "days": "+".join(combo), "train_messages": len(xtr), "threshold": thr,
                         "test_alarm_rate": float((score(fs, test_r2[feats].to_numpy()) > thr).mean())})
    lc = pd.DataFrame(rows)
    lc.to_csv(RESULTS / "learning_curve.csv", index=False)
    # check against step 2b: all R2 training messages
    fs = fit_forests(tr_r2[feats].to_numpy())
    thr_all = np.percentile(score(fs, tune_r2[feats].to_numpy()), THRESHOLD_PERCENTILE)
    test_all = float((score(fs, test_r2[feats].to_numpy()) > thr_all).mean())
    out += ["## Q4. Learning curve over training days (R2)", "",
            f"Training days with at least {MIN_DAYS_CURVE} R2 training messages: " + ", ".join(f"{d} (n={int((tr_r2['day'] == d).sum())})" for d in cdays) +
            f". Every subset of these days is trained ({len(lc)} subsets x {len(SEEDS)} seeds). Threshold = {THRESHOLD_PERCENTILE:.0f}th percentile of the R2 tune scores ({len(tune_r2)} messages). "
            f"Test alarm rate is shown to describe the curve; nothing is chosen from it.", "",
            "| Days in training | Subsets | Training messages (median) | Threshold, median (min to max) | Test alarm rate, median (min to max) |", "|---:|---:|---:|---|---|"]
    for k, g in lc.groupby("k"):
        out.append(f"| {k} | {len(g)} | {int(g['train_messages'].median())} | {g['threshold'].median():.3f} ({g['threshold'].min():.3f} to {g['threshold'].max():.3f}) | "
                   f"{g['test_alarm_rate'].median():.2%} ({g['test_alarm_rate'].min():.2%} to {g['test_alarm_rate'].max():.2%}) |")
    out += ["", f"Check against step 2b: all {len(tr_r2)} R2 training messages (days with fewer than {MIN_DAYS_CURVE} included): threshold {thr_all:.4f}, test alarm rate {test_all:.2%} (step 2b: 0.5179 and 2.74%).", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---- figure ---------------------------------------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
                         "savefig.bbox": "tight", "axes.titlelocation": "left", "xtick.labelsize": 7, "ytick.labelsize": 7,
                         "axes.titlesize": 9, "axes.labelsize": 8})
    fig = plt.figure(figsize=(7.2, 6.4))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.0, 1.15], hspace=0.95, wspace=0.55)
    a = fig.add_subplot(gs[0, :])
    reg_cols = ["#d9d9d9", "#a9b8c9", "#2f4b6e", "#7a7a7a"]
    comp_plot = comp.reset_index(drop=True)
    xs = np.arange(len(comp_plot))
    bottom = np.zeros(len(comp_plot))
    for r in range(4):
        share = (comp_plot[f"R{r}"] / comp_plot["total"]).to_numpy() * 100
        a.bar(xs, share, bottom=bottom, color=reg_cols[r], width=0.8, label=f"R{r}")
        bottom += share
    a.set_xticks(xs)
    a.set_xticklabels(comp_plot["day"], rotation=60, ha="right")
    a.set_ylabel("Share of passed messages (%)")
    a.set_ylim(0, 100)
    a.margins(x=0.01)
    a.set_title("The regime mix changes from day to day")
    a.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.12), frameon=False, fontsize=7)
    for sp, c in (("train", "#4c72b0"), ("tune", "#2a9d8f"), ("test", "#8172b3")):
        idx = np.where(comp_plot["split"] == sp)[0]
        a.plot([idx.min() - 0.4, idx.max() + 0.4], [-30, -30], color=c, lw=2.2, clip_on=False)
        a.text(idx.mean(), -35, sp, ha="center", va="top", fontsize=7, color=c)
    a.text(-0.045, 1.08, "a", transform=a.transAxes, fontsize=10, fontweight="bold")

    b = fig.add_subplot(gs[1, 0])
    mat = dm.to_numpy().copy()
    mask = np.eye(len(days), dtype=bool)
    im = b.imshow(np.ma.array(mat, mask=mask), cmap="Blues", vmin=0, vmax=np.nanmax(mat))
    b.set_xticks(range(len(days)))
    b.set_yticks(range(len(days)))
    b.set_xticklabels(days, rotation=90, fontsize=6)
    b.set_yticklabels(days, fontsize=6)
    for i in range(len(days)):
        for j in range(len(days)):
            if i != j:
                b.text(j, i, f"{mat[i, j]:.0f}", ha="center", va="center", fontsize=5.5,
                       color="white" if mat[i, j] > 0.6 * mat.max() else "black")
    b.spines[["left", "bottom"]].set_visible(False)
    b.set_title("Distance between days\nin R2 (percentile points)")

    c = fig.add_subplot(gs[1, 1])
    yy = np.arange(len(days))[::-1]
    for y, d in zip(yy, days):
        rv = np.array(rand_hold[d]) * 100
        c.plot([rv.min(), rv.max()], [y, y], color="#b5b5b5", lw=3, solid_capstyle="round", zorder=1)
        c.scatter(lodo[d] * 100, y, color="#2f4b6e", s=22, zorder=3)
    c.axvline(5, color="#6b6b6b", ls="--", lw=0.8)
    c.set_yticks(yy)
    c.set_yticklabels(days, fontsize=6.5)
    c.set_xlabel("Held-out share above 95th pct (%)")
    c.set_title("Held-out day against\nrandom hold-out")
    c.scatter([], [], color="#2f4b6e", s=22, label="day held out")
    c.plot([], [], color="#b5b5b5", lw=3, label="random range")
    c.legend(loc="lower right", fontsize=5.8, frameon=False, handlelength=0.9, borderaxespad=0.0, bbox_to_anchor=(1.0, 0.03))

    d_ = fig.add_subplot(gs[1, 2])
    jit = np.random.default_rng(1).uniform(-0.12, 0.12, len(lc))
    d_.scatter(lc["k"] + jit, lc["test_alarm_rate"] * 100, s=10, color="#8172b3", alpha=0.6, lw=0)
    med = lc.groupby("k")["test_alarm_rate"].median() * 100
    d_.plot(med.index, med.values, color="#4a3d7a", lw=1.2, marker="_", ms=9)
    d_.axhline(1, color="#6b6b6b", ls="--", lw=0.8)
    d_.text(5.3, 1.06, "tune: 1% by design", ha="right", va="bottom", fontsize=6, color="#6b6b6b")
    d_.set_ylim(0.8, 3.6)
    d_.set_xticks(sorted(lc["k"].unique()))
    d_.set_xlabel("Training days used")
    d_.set_ylabel("Test alarm rate (%)")
    d_.set_title("Test alarm rate by\nnumber of training days")
    fig.canvas.draw()
    y_letter = max(ax.get_position().y1 for ax in (b, c, d_)) + 0.085
    for ax, letter, dx in ((b, "b", 0.115), (c, "c", 0.075), (d_, "d", 0.075)):
        fig.text(ax.get_position().x0 - dx, y_letter, letter, fontsize=10, fontweight="bold", va="bottom")
    fig.savefig(RESULTS / "fig_b1_baseline_stability.png")
    plt.close(fig)
    print("\n".join(out))


if __name__ == "__main__":
    main()
