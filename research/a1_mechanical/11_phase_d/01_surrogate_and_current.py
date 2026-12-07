"""Phase D (offline slice): explanation layer and the current channel, on the exported data.

Phase D of the plan: (1) a Pi-gateway explanation layer (LIME / Random Forest), (2) a Park/DQ motor current
signature channel on the current sensor, (3) logging real fault events as informal labels.
What can be done on the exported data:

  D1 A Random Forest surrogate of the step 2 forest alarms (what a gateway-side forest explanation would use),
     compared with the LIME reasons of step 4c. Reference: the forest's own alarms.
  D2 What the export holds for the current channel (mean and rms of raw counts, no spectrum), and what it shows.
  D3 Which current frequencies a bearing defect could produce at the nameplate speed, and whether a 1.5 s window
     at 1000 Hz can separate them from the mains lines. Arithmetic only.

Not possible here: a spectrum of the current (no raw captures in the export), a Park/DQ vector (needs two or
three phase currents; the node has one clamp as described in the project documents), a fault event.
"""
import platform

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
import sklearn
from matplotlib.patches import Patch
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestClassifier

from paths import IF_SCORES, LIME_ALARMS, MODEL_TABLE, RESULTS, WIDE

THRESHOLD_PERCENTILE = 99.0                                  # as step 2 (tune scores)
SEEDS = (0, 1, 2, 3, 4)
RF_TREES = 300                                               # D: my pick, scikit-learn default is 100
MAIN_START_UTC = pd.Timestamp("2026-11-01 18:30", tz="UTC")  # 2026-11-02 00:00 UTC+05:30
# Nameplate inputs, as Phase A (08_phase_a/01_bearing_and_coverage.py)
N_BALLS, BALL_D_MM, PITCH_D_MM, CONTACT_DEG = 8, 28.575, 125.0, 0.0
RATED_RPM, SYNC_RPM, MAINS_HZ = 1485.0, 1500.0, 50.0
CURRENT_FS_HZ, CURRENT_WINDOW_S = 1000.0, 1.5                # constants of step 4a (firmware config), not measured
COLS = {"train": "#4c72b0", "tune": "#2a9d8f", "test": "#8172b3"}


def bearing_lines(fr):
    x = BALL_D_MM / PITCH_D_MM * np.cos(np.radians(CONTACT_DEG))
    return {"BPFO": N_BALLS / 2 * fr * (1 - x), "BPFI": N_BALLS / 2 * fr * (1 + x),
            "BSF": PITCH_D_MM / (2 * BALL_D_MM) * fr * (1 - x ** 2), "FTF": fr / 2 * (1 - x)}


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(MODEL_TABLE, index_col=0, keep_default_na=False, na_values=[""])
    scores = pd.read_csv(IF_SCORES).set_index("time_utc")
    feats = [c for c in table.columns if c != "split"]
    split = table["split"].astype(str)
    thr = np.percentile(scores.loc[scores["split"] == "tune", "score"], THRESHOLD_PERCENTILE)
    alarm = (scores["score"].reindex(table.index) > thr).astype(int)
    out = ["# Phase D (offline slice): explanation layer and current channel", "",
           "Regimes and alarms describe sensor readings. They are NOT pump states or faults (no pump log, no event log exists).", "",
           "## Environment",
           f"- Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}, scipy {scipy.__version__}, scikit-learn {sklearn.__version__}",
           f"- Forest threshold (99th percentile of tune scores): {thr:.4f}; features: {len(feats)}; messages: {len(table):,}", ""]

    # ---- D1 Random Forest surrogate -------------------------------------------------------------------------------
    tr = split == "train"
    ev = split.isin(["tune", "test"])
    rows, imps = [], []
    for sd in SEEDS:
        rf = RandomForestClassifier(n_estimators=RF_TREES, class_weight="balanced_subsample", random_state=sd, n_jobs=-1)
        rf.fit(table.loc[tr, feats], alarm[tr])
        pred = rf.predict(table[feats])
        imps.append(pd.Series(rf.feature_importances_, index=feats))
        for name, m in (("train (in-sample)", tr), ("tune", split == "tune"), ("test", split == "test"), ("tune + test", ev)):
            y, p = alarm[m], pd.Series(pred, index=table.index)[m]
            tp = int(((y == 1) & (p == 1)).sum())
            rows.append({"seed": sd, "set": name, "alarms": int(y.sum()), "predicted": int(p.sum()), "tp": tp,
                         "recall": tp / max(int(y.sum()), 1), "precision": tp / max(int(p.sum()), 1)})
    res = pd.DataFrame(rows)
    res.to_csv(RESULTS / "rf_surrogate_fidelity.csv", index=False)
    imp = pd.concat(imps, axis=1)
    imp_med = imp.median(axis=1).sort_values(ascending=False)
    imp.assign(median=imp.median(axis=1)).sort_values("median", ascending=False).to_csv(RESULTS / "rf_importance.csv")
    lime = pd.read_csv(LIME_ALARMS)
    lime_counts = pd.Series([r for s in lime["reasons"] for r in s.split(";")]).value_counts()
    top_rf, top_lime = list(imp_med.index[:3]), list(lime_counts.index[:3])
    out += ["## D1. Random Forest surrogate of the step 2 forest alarms", "",
            f"Setting (D, my pick): {RF_TREES} trees, class_weight balanced_subsample, other scikit-learn defaults, seeds {SEEDS[0]} to {SEEDS[-1]}. "
            f"Trained on the train days only (labels: forest alarm yes or no, {int(alarm[tr].sum())} of {int(tr.sum()):,}); tune and test days are held out.", "",
            "| Held-out set | Forest alarms | Recall of the surrogate (median, range over seeds) | Precision (median, range) |", "|---|---:|---|---|"]
    for name in ("train (in-sample)", "tune", "test", "tune + test"):
        r = res[res["set"] == name]
        out.append(f"| {name} | {int(r['alarms'].iloc[0])} | {r['recall'].median():.0%} ({r['recall'].min():.0%} to {r['recall'].max():.0%}) | "
                   f"{r['precision'].median():.0%} ({r['precision'].min():.0%} to {r['precision'].max():.0%}) |")
    out += ["", "Fidelity here means agreement with the forest's alarms, not with any pump condition.", "",
            "Top 5 features by impurity importance (median over seeds), next to how often LIME named each as one of its three reasons (step 4c, all 134 alarms):", "",
            "| Feature | RF importance | Alarms where LIME named it |", "|---|---:|---:|"]
    for f in imp_med.index[:5]:
        out.append(f"| {f} | {imp_med[f]:.3f} | {int(lime_counts.get(f, 0))} |")
    both = len(set(top_rf) & set(top_lime))
    out += ["", f"Top 3 of the surrogate: {', '.join(top_rf)}. Top 3 of LIME: {', '.join(top_lime)}. Shared: {both} of 3.",
            "Impurity importance is computed on the training days and is biased towards features with many distinct values (a known property of the method; not tested here). "
            "It describes the surrogate, not the forest and not the pump.",
            "The two lists differ because they answer different questions: the surrogate's importance is global (what separates alarms from non-alarms across the training days), "
            "LIME's reasons are local (what pushes one window's score). Both describe the same forest, so a gateway message built from one would read differently from one built from the other (B). "
            "Which one a reader should trust is not settled by this data; step 4c's occlusion check already found only partial agreement with LIME.", ""]

    # ---- D2 current channel ---------------------------------------------------------------------------------------
    w = pd.read_csv(WIDE, dtype=str, keep_default_na=False)
    w["t"] = pd.to_datetime(w["time_utc"], format="ISO8601", utc=True)
    w = w[w["t"] >= MAIN_START_UTC].copy()
    for c in ("current_mean_raw", "current_rms_raw"):
        w[c] = pd.to_numeric(w[c], errors="coerce")
    n_bad = int((w["current_rms_raw"] < w["current_mean_raw"]).sum())
    w["ac"] = np.sqrt(np.clip(w["current_rms_raw"] ** 2 - w["current_mean_raw"] ** 2, 0, None))
    ac = w["ac"]
    q = ac.quantile([0.01, 0.5, 0.99])
    j = table[[]].join(w.set_index("time_utc")[["ac", "current_mean_raw"]], how="left")
    j["split"] = split
    rho = {f: spearmanr(table[f], j["ac"], nan_policy="omit")[0] for f in feats}
    rho_s = pd.Series(rho)
    top_rho = rho_s.abs().sort_values(ascending=False)
    rho_mean = {f: spearmanr(table[f], j["current_mean_raw"], nan_policy="omit")[0] for f in feats}
    rows_c = [{"split": s, "n": int((j["split"] == s).sum()), "median": j.loc[j["split"] == s, "ac"].median(),
               "p1": j.loc[j["split"] == s, "ac"].quantile(.01), "p99": j.loc[j["split"] == s, "ac"].quantile(.99)} for s in ("train", "tune", "test")]
    pd.DataFrame(rows_c).to_csv(RESULTS / "current_ac_by_split.csv", index=False)
    out += ["## D2. What the export holds for the current channel", "",
            "The export has two numbers per message for the current channel: `current_mean_raw` and `current_rms_raw`, in raw counts (units not stated in the export). No spectrum is stored, "
            "and the raw captures are not in the export, so no motor current spectrum and no Park/DQ vector can be computed from it.", "",
            "Assumption (D): `current_rms_raw` is the root mean square of the same raw samples as `current_mean_raw`, offset included. "
            f"Consistent with it: rms is below the mean in {n_bad} of {len(w):,} messages (it cannot be for the same samples). It does not prove it; the firmware computation is the source to check. "
            "Under it the alternating part is AC = sqrt(rms^2 - mean^2).", "",
            f"- Mean of the raw counts: median {w['current_mean_raw'].median():.1f}, 1st to 99th percentile {w['current_mean_raw'].quantile(.01):.1f} to {w['current_mean_raw'].quantile(.99):.1f}",
            f"- AC part (counts): median {q[0.5]:.1f}, 1st to 99th percentile {q[0.01]:.1f} to {q[0.99]:.1f}, minimum {ac.min():.1f}, maximum {ac.max():.1f}; no message is near zero, none is bimodal "
            f"(share of messages with AC below 40 counts: {(ac < 40).mean():.2%})",
            f"- Lag-1 autocorrelation of AC over messages that passed the vibration checks: {j['ac'].dropna().autocorr(1):.2f}", "",
            "| Split | Messages | AC median | AC 1st to 99th percentile |", "|---|---:|---:|---|"]
    for r in rows_c:
        out.append(f"| {r['split']} | {r['n']:,} | {r['median']:.1f} | {r['p1']:.1f} to {r['p99']:.1f} |")
    out += ["", f"Spearman correlation of AC with each of the 22 vibration features, messages that passed the vibration checks ({int(j['ac'].notna().sum()):,}): largest absolute value {top_rho.iloc[0]:.3f} "
            f"({top_rho.index[0]}); with the mean counts the largest is {pd.Series(rho_mean).abs().max():.3f}.", "",
            "What this shows: the alternating part of the current channel is steady (about 105 counts, 79 to 134 over 98% of messages) and does not follow the vibration level. "
            "What it does not show: what the 105 counts are. They could be motor current, mains pickup on an unloaded lead or a noise floor; the export cannot tell. "
            "It is therefore not shown to be a motor on/off signal (C), and no pump state is taken from it.", ""]

    # ---- D3 frequencies --------------------------------------------------------------------------------------------
    fr, fr_sync = RATED_RPM / 60, SYNC_RPM / 60
    bl, bl_s = bearing_lines(fr), bearing_lines(fr_sync)
    res_hz = 1 / CURRENT_WINDOW_S
    out += ["## D3. Where a bearing defect would appear in the line current (arithmetic)", "",
            f"Inputs: mains {MAINS_HZ:.0f} Hz (assumed; the plate is a 50 Hz motor), shaft {fr:.2f} Hz at {RATED_RPM:.0f} rpm (rated, not measured), bearing frequencies from Phase A "
            f"(8 balls of {BALL_D_MM} mm, pitch {PITCH_D_MM:.0f} mm, contact angle 0 declared). Current channel: {CURRENT_FS_HZ:.0f} Hz for {CURRENT_WINDOW_S} s (step 4a constants, firmware config, not measured), "
            f"so the Nyquist limit is {CURRENT_FS_HZ / 2:.0f} Hz and the bin spacing is {res_hz:.2f} Hz (zero padding does not improve it). Whether the node low-pass filters before sampling is not known.", "",
            "Line-current components expected at |f_mains +/- k x f_v| for a vibration frequency f_v (form as stated in the sources at the end; only search extracts of them were read, not the full texts). "
            "Distance to the nearest mains harmonic (multiples of 50 Hz) is given because a line closer than the bin spacing cannot be told from it.", "",
            "| f_v | f_v (Hz) | k | Line (Hz) | Nearest mains harmonic (Hz) | Distance (Hz) | Resolvable (distance above 2 bins) | Shift at 1500 rpm (Hz) |", "|---|---:|---:|---:|---:|---:|---|---:|"]
    line_rows = []
    for name in ("BPFO", "BPFI", "BSF", "FTF"):
        for k in (1, 2):
            for sign in (-1, 1):
                line = abs(MAINS_HZ + sign * k * bl[name])
                line_s = abs(MAINS_HZ + sign * k * bl_s[name])
                nearest = MAINS_HZ * round(line / MAINS_HZ)
                dist = abs(line - nearest)
                line_rows.append({"f_v": name, "f_v_hz": bl[name], "k": k, "sign": sign, "line_hz": line, "nearest_mains": nearest,
                                  "distance_hz": dist, "resolvable": dist > 2 * res_hz, "shift_1500": line_s - line, "below_nyquist": line < CURRENT_FS_HZ / 2})
    lines = pd.DataFrame(line_rows)
    lines.to_csv(RESULTS / "current_line_frequencies.csv", index=False)
    for r in lines.itertuples():
        out.append(f"| {r.f_v} | {r.f_v_hz:.2f} | {r.k} | {r.line_hz:.2f} | {r.nearest_mains:.0f} | {r.distance_hz:.2f} | {'yes' if r.resolvable else 'NO'} | {r.shift_1500:+.2f} |")
    n_no = int((~lines["resolvable"]).sum())
    out += ["", f"Lines closer to a mains harmonic than two bins: {n_no} of {len(lines)}. Lines above Nyquist: {int((~lines['below_nyquist']).sum())}. "
            f"Shaft-frequency sidebands for comparison: {MAINS_HZ - fr:.2f} Hz and {MAINS_HZ + fr:.2f} Hz.", "",
            "Two limits no arithmetic removes: (1) published work reports bearing signatures are harder to detect in the current than in vibration, inner race defects especially, so a non-detection in the current is weak evidence; "
            "(2) the sensor in use is on the motor, and the current sees the motor bearings only if the defect modulates the air gap.", ""]

    # ---- Park/DQ ---------------------------------------------------------------------------------------------------
    out += ["## Park/DQ channel: what it needs", "",
            "A Park (dq) vector is built from the phase currents: the alpha and beta components need at least two independent phase currents (for example i_alpha = i_a and "
            "i_beta = (i_a + 2 i_b) / sqrt(3)), and the dq rotation then needs the supply angle. The node has one clamp on one conductor (as the project documents describe it; confirm), "
            "so the vector cannot be formed from this sensor as it is (A, by the definition; textbook check pending as for the Phase A formulas). "
            "A single-phase quadrature built another way (for example from a Hilbert transform) is a different method; whether it is used in the literature for this purpose was not checked here (C until sourced).", "",
            "Needed to go further (for you): a second clamp on another phase, or confirm the current is single-phase; the clamp model and burden (the full-scale count range decides whether 105 counts is a motor current or hum); "
            "and one raw 1.5 s current capture from the Pi, to see the line spectrum.", ""]
    out += ["## Sources (extracts read on 2026-12-08; full texts not read, so formulas are not yet checked against them)", "",
            "- Blödt M. et al., models for bearing damage detection in induction motors using stator current analysis (IEEE Trans. Ind. Electron.), HAL copy: https://hal.archives-ouvertes.fr/hal-00270747/file/04438690.pdf",
            "- Immovilli F., Cocconcelli M., experimental investigation of shaft radial load effect on bearing fault signatures detection (IEEE Trans. Ind. Appl.), post-print: https://iris.unimore.it/bitstream/11380/1152657/3/POST_PRINT_tia.2016.2633236.pdf",
            "- Stator current analysis for bearing damage detection in induction motors (abstract: current signatures are harder to detect than vibration, inner race very difficult): https://khazna.ku.ac.ae/en/publications/stator-current-analysis-for-bearing-damage-detection-in-induction/",
            "- The form |f_fundamental +/- k f_v| is printed in the text of US patent 9645046 (https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9645046), a weak source; check it in Blödt or Schoen before thesis use.", ""]
    (RESULTS / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---- figure ----------------------------------------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
                         "savefig.bbox": "tight", "axes.titlelocation": "left", "xtick.labelsize": 7, "ytick.labelsize": 7,
                         "axes.titlesize": 9, "axes.labelsize": 8})
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(7.2, 3.1), gridspec_kw={"width_ratios": [1.1, 1, 1.25], "wspace": 0.95})
    top = imp_med.index[:5][::-1]
    a.barh(range(len(top)), [imp_med[f] for f in top], color="#6b6b6b", height=0.6)
    a.set_yticks(range(len(top)))
    a.set_yticklabels(list(top), fontsize=6)
    a.set_xlabel("Forest importance")
    a.set_title("What a surrogate forest\nuses to copy the alarms")
    a.text(-1.25, 1.2, "a", transform=a.transAxes, fontsize=10, fontweight="bold")
    bins = np.arange(40, 190, 4)
    for s in ("train", "tune", "test"):
        v = j.loc[j["split"] == s, "ac"].dropna()
        b.hist(v, bins=bins, density=True, histtype="step", color=COLS[s], lw=1.3, label=s)
    b.set_xlabel("Alternating part of the\ncurrent channel (counts)")
    b.set_ylabel("Share of messages (density)")
    b.set_title("Current channel is steady\nand never near zero")
    b.legend(fontsize=6, frameon=False, loc="upper right", handlelength=1.2)
    b.text(-0.42, 1.2, "b", transform=b.transAxes, fontsize=10, fontweight="bold")
    for h in np.arange(MAINS_HZ, 500, MAINS_HZ):
        c.axvline(h, color="#d9d9d9", lw=1.0, zorder=0)
    for r in lines.itertuples():
        c.vlines(r.line_hz, 0, 1 if r.k == 1 else 0.6, color="#d98e04", lw=0.9)
    c.set_xlim(0, 500)
    c.set_ylim(0, 1.4)
    c.set_yticks([])
    c.set_xlabel("Frequency in the line current (Hz)")
    c.set_title("Bearing lines against the\nmains lines (grey)")
    c.legend(handles=[Patch(color="#d9d9d9", label="mains harmonics"), Patch(color="#d98e04", label="|50 +/- k f_v|")],
             fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.02), ncol=2, handlelength=1.0, columnspacing=0.8)
    c.text(-0.1, 1.2, "c", transform=c.transAxes, fontsize=10, fontweight="bold")
    fig.savefig(RESULTS / "fig_d1_surrogate_and_current.png")
    plt.close(fig)
    print("\n".join(out))


if __name__ == "__main__":
    main()
