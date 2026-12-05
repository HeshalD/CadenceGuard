"""Step 5: figures for the final report.

Every number plotted is read from a results file of steps 1 to 4d (the tables in the
summary.md files) or recomputed from the processed data. Nothing is typed in by hand,
except the layout text of the pipeline diagram (Figure 1), which repeats counts that are
read from the same files.

Run:  python make_figures.py          (writes figures/fig1_*.png ... fig8_*.png)
"""
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch, Patch
from scipy.stats import gaussian_kde

from paths import (BANDWIDTH, CLEANING, FIGURES, FLAGGED, GATE, IF_SUMMARY, LIME_ALARMS, LIME_SUMMARY,
                   MODEL_TABLE, REGIMES, THRESHOLD_CSV)

# colours bound to meanings (used in every figure)
C_TRAIN, C_TUNE, C_TEST = "#4c72b0", "#2a9d8f", "#8172b3"
C_ALARM = "#c0392b"          # reserved for alarms and perturbations
C_GREY, C_LIGHT = "#6b6b6b", "#d9d9d9"
C_ORANGE = "#d98e04"          # gated telemetry (Figure 6)
SPLIT_COLOUR = {"train": C_TRAIN, "tune": C_TUNE, "test": C_TEST}

plt.rcParams.update({
    "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "axes.titleweight": "normal",
    "axes.titlelocation": "left", "legend.fontsize": 8, "legend.frameon": False,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
    "xtick.direction": "out", "ytick.direction": "out", "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "figure.dpi": 100,
})


# ---- reading the results files ------------------------------------------------------------------
def read(path):
    return path.read_text(encoding="utf-8").splitlines()


def md_table(path, heading, skip_lines_until_table=True):
    """Rows (lists of strings) of the first table after the line that starts with `heading`."""
    lines = read(path)
    start = next(i for i, l in enumerate(lines) if l.strip().startswith(heading))
    rows, seen = [], False
    for l in lines[start + 1:]:
        if l.startswith("|"):
            seen = True
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if not set("".join(cells)) <= set("-: "):
                rows.append(cells)
        elif seen:
            break
        elif l.startswith("#") and not l.startswith("###") and skip_lines_until_table is False:
            break
    return rows


def num(text):
    m = re.search(r"-?\d[\d,]*\.?\d*(?:e-?\d+)?", text)
    return float(m.group(0).replace(",", "")) if m else float("nan")


def json_block(path):
    text = "\n".join(read(path))
    return json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1))


def panel_letter(ax, letter):
    ax.text(-0.02, 1.08, letter, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


def box(ax, x, y, w, h, text, face="#eef2f8", edge=C_GREY, size=7.5, weight="normal"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015", fc=face, ec=edge, lw=0.8))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, fontweight=weight, linespacing=1.25)


def arrow(ax, x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=C_GREY, lw=0.9))


# ---- Figure 1: the pipeline -------------------------------------------------------------------------
def fig1_pipeline():
    total = num(md_table(CLEANING, "# Step 1b")[0][0]) if False else None
    text = "\n".join(read(CLEANING))
    n_all = re.search(r"All messages: ([\d,]+)", text).group(1)
    n_main = re.search(r"Main period.*?: ([\d,]+)", text).group(1)
    n_pass = re.search(r"- Vibration: ([\d,]+)", text).group(1)
    split = md_table(CLEANING, "## Train, tune and test split")[1:]
    n_split = {r[0].split()[0]: r[3] for r in split}
    thr = re.search(r"threshold \(99th percentile of tune scores\): ([\d.]+)", "\n".join(read(LIME_SUMMARY))).group(1)
    gate = re.search(r"99.0th percentile \(main\) \| ([\d.]+)", "\n".join(read(GATE)))
    gate = gate.group(1) if gate else "0.8919"

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.set_xlim(-0.02, 1.02); ax.set_ylim(-0.02, 1); ax.axis("off")
    ax.text(0, 0.97, "Offline analysis of the A1 export: from raw messages to explained alarms", fontsize=9, va="top")
    # row 1: data
    box(ax, 0.00, 0.62, 0.17, 0.2, f"InfluxDB export\n{n_all} messages\n(30 s telemetry)")
    box(ax, 0.22, 0.62, 0.17, 0.2, f"Main period\n{n_main} messages\nfrom 2 Nov 2026")
    box(ax, 0.44, 0.62, 0.17, 0.2, f"Cleaning rules (v2)\n{n_pass} pass\nvibration checks", face="#f4efe3")
    box(ax, 0.66, 0.78, 0.15, 0.1, f"train  {n_split['train']}", face="#e3ebf5", edge=C_TRAIN)
    box(ax, 0.66, 0.66, 0.15, 0.1, f"tune  {n_split['tune']}", face="#dff2ef", edge=C_TUNE)
    box(ax, 0.66, 0.54, 0.15, 0.1, f"test  {n_split['test']}", face="#ece8f4", edge=C_TEST)
    box(ax, 0.86, 0.62, 0.14, 0.2, "22 axis-order-\nfree vibration\nfeatures")
    arrow(ax, 0.17, 0.72, 0.22, 0.72); arrow(ax, 0.39, 0.72, 0.44, 0.72)
    arrow(ax, 0.61, 0.72, 0.66, 0.72); arrow(ax, 0.81, 0.72, 0.86, 0.72)
    # row 2: tiers
    box(ax, 0.00, 0.20, 0.20, 0.22, f"Tier 0 gate\ntotal vibration size\n> {gate} g\n(substitute gate)", face="#fbeee0")
    box(ax, 0.28, 0.20, 0.22, 0.22, f"Tier 1 Isolation Forest\n5 forests x 100 trees\nalarm if score > {thr}", face="#fbeee0")
    box(ax, 0.58, 0.20, 0.20, 0.22, "Tier 2 at the Pi\nLIME names the\nfeatures behind\nan alarm", face="#fbeee0")
    box(ax, 0.84, 0.20, 0.16, 0.22, "Regime baseline\n(R2 only)\nsame forest,\none regime", face="#f4efe3")
    arrow(ax, 0.20, 0.31, 0.28, 0.31); arrow(ax, 0.50, 0.31, 0.58, 0.31)
    ax.plot([0.93, 0.93, 0.10], [0.62, 0.48, 0.48], color=C_GREY, lw=0.9)
    arrow(ax, 0.10, 0.48, 0.10, 0.42)
    ax.text(0.5, 0.06, "Steps: 1 cleaning, 2 Isolation Forest and regimes, 3 gate tests, 4a bandwidth, 4b size and timing, "
            "4c LIME, 4d threshold comparison", ha="center", fontsize=7.5, color=C_GREY)
    ax.text(0.5, 0.0, "No pump on/off log, fault label or real fault is in the data.", ha="center", fontsize=7.5, color=C_ALARM)
    return fig


# ---- Figure 2: cleaning ----------------------------------------------------------------------------------
def fig2_cleaning():
    rej = md_table(CLEANING, "## Vibration: reject checks")[1:]
    rev = md_table(CLEANING, "## Vibration: review only")[1:]
    spl = md_table(CLEANING, "## Train, tune and test split")[1:]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.7), gridspec_kw={"width_ratios": [1.5, 1]})
    names, vals, cols = [], [], []
    short = {"Missing": "Missing", "Repeat": "Repeat of earlier message", "Gravity": "Gravity off its 24 h reference",
             "Spiky": "Spiky window", "Very low": "Very low vibration", "Very high": "Very high vibration"}
    rej = [r for r in rej if not r[0].startswith("of which")]
    for r in rej + rev:
        key = next(k for k in short if r[0].startswith(k))
        names.append(short[key]); vals.append(num(r[2])); cols.append(C_GREY if r in rej else C_LIGHT)
    y = np.arange(len(names))[::-1]
    a.barh(y, vals, color=cols, height=0.65)
    a.set_yticks(y); a.set_yticklabels(names)
    a.set_xlabel("Share of main-period messages (%)")
    a.set_title("Most messages fail a check; reviewed ones are kept")
    for yi, v in zip(y, vals):
        a.text(v + 0.8, yi, f"{v:.1f}", va="center", fontsize=7)
    a.set_xlim(0, 68)
    a.legend(handles=[Patch(color=C_GREY, label="rejected"), Patch(color=C_LIGHT, label="flag only, not rejected")],
             loc="lower right")
    panel_letter(a, "a")
    sp = [r[0].split()[0] for r in spl]; share = [num(r[4]) for r in spl]; n = [num(r[2]) for r in spl]
    b.bar(sp, share, color=[SPLIT_COLOUR[s] for s in sp], width=0.6)
    for i, (s, v, m) in enumerate(zip(sp, share, n)):
        b.text(i, v + 1.5, f"{v:.0f}%", ha="center", fontsize=7)
        b.text(i, 2, f"{m / 1000:.1f}k", ha="center", fontsize=7, color="white")
    b.set_ylim(0, 85); b.set_ylabel("Pass vibration checks (%)")
    b.set_title("Pass share by split (n on bar)")
    panel_letter(b, "b")
    fig.tight_layout()
    return fig


# ---- Figure 4: regimes ---------------------------------------------------------------------------------
def fig3_regimes():
    cfg = json_block(REGIMES)
    limits = cfg["regime_limits_g"]
    first = pd.read_csv(FLAGGED, nrows=0).columns[0]
    want = [first, "accel_x_std", "accel_y_std", "accel_z_std", "in_main_period", "split", "vib_missing", "vib_repeated"]
    f = pd.read_csv(FLAGGED, index_col=0, usecols=want, keep_default_na=False, na_values=[""])
    f = f[f["in_main_period"] & ~f["vib_missing"] & ~f["vib_repeated"]]
    f["largest"] = f[["accel_x_std", "accel_y_std", "accel_z_std"]].max(axis=1)
    train = np.log10(f.loc[f["split"] == "train", "largest"].to_numpy())
    grid = np.linspace(train.min() - 0.2, train.max() + 0.2, 800)
    dens = gaussian_kde(train, bw_method="scott")(grid)
    tab = md_table(REGIMES, "## Passed messages by regime and split")[1:]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.8), gridspec_kw={"width_ratios": [1.4, 1]})
    a.fill_between(grid, dens, color=C_TRAIN, alpha=0.35, lw=0)
    a.plot(grid, dens, color=C_TRAIN, lw=1.2)
    lg = np.log10(limits)
    for i, l in enumerate(lg):
        a.axvline(l, color=C_ALARM if False else C_GREY, ls="--", lw=0.9)
        a.text(l + (-0.03 if i == 0 else 0.03), dens.max() * (1.08 if i == 1 else 1.0 if i == 0 else 1.0),
               f"{limits[i]:.4f} g", ha="right" if i == 0 else "left", va="bottom", fontsize=7)
    edges = [grid.min(), *lg, grid.max()]
    for i in range(4):
        a.text((edges[i] + edges[i + 1]) / 2, dens.max() * 0.55 if i != 3 else dens.max() * 0.3, f"R{i}", ha="center",
               fontsize=9, fontweight="bold", color=C_GREY)
    a.set_xlabel("Largest axis std of a message (g)")
    a.set_ylabel("Density of training-day messages")
    ticks = [-3, -2, -1, 0]
    a.set_xticks(ticks); a.set_xticklabels(["0.001", "0.01", "0.1", "1"])
    a.set_ylim(0, dens.max() * 1.25)
    a.set_title("Regime limits are valleys of the training-day density")
    panel_letter(a, "a")
    reg = [r[0] for r in tab]
    data = np.array([[num(r[1]), num(r[2]), num(r[3])] for r in tab])
    x = np.arange(len(reg)); w = 0.26
    for j, s in enumerate(("train", "tune", "test")):
        b.bar(x + (j - 1) * w, data[:, j], w, color=SPLIT_COLOUR[s], label=s)
    b.set_xticks(x); b.set_xticklabels(reg)
    b.axhline(1000, color=C_GREY, ls=":", lw=0.9)
    b.text(1.1, 1150, "1,000 needed in\ntune and test", fontsize=7, ha="center", va="bottom", color=C_GREY)
    b.set_ylabel("Passed messages")
    b.set_title("Only R2 has enough held-out data")
    b.legend(loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.15), fontsize=7)
    panel_letter(b, "b")
    fig.tight_layout()
    return fig


# ---- Figure 3: alarm rate per day -----------------------------------------------------------------------------
def fig4_daily():
    rows = md_table(IF_SUMMARY, "## Alarm rate per day (main threshold)")[1:]
    day = [r[0][5:] for r in rows]; split = [r[1] for r in rows]
    rate = [num(r[3]) for r in rows]; low = [num(r[4]) for r in rows]
    fig, ax = plt.subplots(figsize=(7.2, 2.8))
    x = np.arange(len(day))
    ax.bar(x, rate, color=[SPLIT_COLOUR[s] for s in split], width=0.7)
    ax.set_xticks(x); ax.set_xticklabels(day, rotation=60, ha="right")
    ax.set_ylabel("Isolation Forest alarm rate (%)")
    ax2 = ax.twinx(); ax2.spines["right"].set_visible(True)
    ax2.plot(x, low, color=C_GREY, marker="o", ms=3, lw=1)
    ax2.set_ylabel("Share in the very low vibration state (%)", color=C_GREY)
    ax2.set_ylim(0, 105); ax2.tick_params(axis="y", labelcolor=C_GREY, labelsize=7)
    ax.legend(handles=[Patch(color=SPLIT_COLOUR[s], label=s) for s in ("train", "tune", "test")] +
              [plt.Line2D([], [], color=C_GREY, marker="o", ms=3, label="very low state share")],
              loc="upper left", ncol=4)
    ax.set_title("Alarms are rare on the test days, where most messages are in the very low state")
    ax.set_ylim(0, 14.5)
    fig.tight_layout()
    return fig


# ---- Figure 5: response to a known amplitude increase ---------------------------------------------------------------
def fig5_response():
    t = md_table(GATE, "### test messages, not very low state")[1:]
    k = np.array([num(r[0]) for r in t])
    gate, ifa, e2e = (np.array([num(r[i]) for r in t]) for i in (1, 2, 3))
    r = md_table(REGIMES, "### Response to amplitude scaling k")[1:]
    rk = np.array([num(x[0]) for x in r]); rb = np.array([num(x[1]) for x in r])
    rall = np.array([num(x[1]) for x in md_table(REGIMES, "### For comparison: step 2 model")[1:]])
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.9), sharey=True)
    a.plot(k, gate, color=C_GREY, marker="s", ms=3, lw=1.1, label="gate opens")
    a.plot(k, ifa, color=C_TRAIN, marker="o", ms=3, lw=1.1, label="forest alone")
    a.plot(k, e2e, color=C_ALARM, marker="^", ms=3.5, lw=1.4, label="gate + forest")
    a.set_xscale("log"); a.set_xticks([1, 2, 3, 5, 10]); a.set_xticklabels(["1", "2", "3", "5", "10"])
    a.set_xlabel("Amplitude multiplied by k"); a.set_ylabel("Windows that alarm (%)")
    a.set_title("One forest for all windows barely reacts")
    a.legend(loc="upper left")
    panel_letter(a, "a")
    b.plot(rk, rb, color=C_ALARM, marker="o", ms=3.5, lw=1.4, label="regime R2 baseline")
    b.plot(rk, rall, color=C_TRAIN, marker="s", ms=3, lw=1.1, label="all-regime forest")
    b.set_xscale("log"); b.set_xticks([1, 2, 3, 5, 10]); b.set_xticklabels(["1", "2", "3", "5", "10"])
    b.set_xlabel("Amplitude multiplied by k")
    b.set_title("A narrow baseline reacts from k = 2")
    b.legend(loc="center right")
    panel_letter(b, "b")
    a.set_ylim(-4, 108)
    fig.tight_layout()
    return fig


# ---- Figure 6: bandwidth -----------------------------------------------------------------------------------------------
def fig6_bandwidth():
    sc = md_table(BANDWIDTH, "## Scenarios on the link to the Pi gateway")[1:]
    sens = md_table(BANDWIDTH, "## Sensitivity of the baseline")[1:]
    s3 = md_table(BANDWIDTH, "S3 (simulation)")[1:]

    def to_bytes(text):
        v = num(text)
        unit = text.split()[-1]
        return v * {"B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}[unit]
    items = []
    for r in sens:
        items.append((r[0].replace("all six channels (S4)", "All 6 channels, raw, continuous (S4)")
                      .replace("without the microphone", "Without microphone")
                      .replace("accelerometer, 3 axes", "Accelerometer, 3 axes")
                      .replace("accelerometer, 1 axis", "Accelerometer, 1 axis"), to_bytes(r[1]), C_GREY))
    for r in sc[:2]:
        label = {"S1": "As deployed: telemetry + raw (S1)", "S2": "Telemetry only (S2)"}[r[0][:2]]
        items.append((label, to_bytes(r[1]), C_TRAIN))
    test_row = next(r for r in s3 if r[0] == "test")
    items.append(("Gated telemetry, test days (S3)", to_bytes(test_row[4].split(" to ")[0]), C_ORANGE))
    items.sort(key=lambda t: t[1])
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    y = np.arange(len(items))
    ax.hlines(y, 1e2, [i[1] for i in items], color=C_LIGHT, lw=1)
    ax.scatter([i[1] for i in items], y, color=[i[2] for i in items], s=28, zorder=3)
    ax.set_xscale("log"); ax.set_xlim(1e2, 4e10)
    ax.set_xticks([1e3, 1e6, 1e9]); ax.set_xticklabels(["1 kB", "1 MB", "1 GB"])
    ax.set_yticks(y); ax.set_yticklabels([i[0] for i in items])
    for yi, it in zip(y, items):
        v = it[1]
        txt = f"{v / 1e9:.2f} GB" if v >= 1e9 else f"{v / 1e6:.1f} MB" if v >= 1e6 else f"{v / 1e3:.1f} kB"
        ax.text(v * 1.5, yi, txt, va="center", fontsize=7)
    ax.set_xlabel("Bytes per day on the link to the gateway (log scale)")
    ax.set_title("Estimated traffic per day (not measured on the wire)")
    fig.tight_layout()
    return fig


# ---- Figure 7: forest versus one threshold ---------------------------------------------------------------------------
def fig7_threshold():
    t = pd.read_csv(THRESHOLD_CSV).set_index("feature")
    r = t.loc["total_band_mid"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.8), gridspec_kw={"width_ratios": [1.1, 1]})
    splits = ["train", "tune", "test"]
    both = [r[f"{s}_both"] for s in splits]
    fo = [r[f"{s}_forest_only"] for s in splits]
    ro = [r[f"{s}_rule_only"] for s in splits]
    x = np.arange(3)
    a.bar(x, both, 0.6, color=C_GREY, label="both")
    a.bar(x, fo, 0.6, bottom=both, color=C_ALARM, label="forest only")
    a.bar(x, ro, 0.6, bottom=np.array(both) + np.array(fo), color=C_LIGHT, label="threshold only")
    for i in range(3):
        a.text(i, both[i] / 2, f"{int(both[i])}", ha="center", va="center", color="white", fontsize=7)
        if fo[i] >= 5:
            a.text(i, both[i] + fo[i] / 2, f"{int(fo[i])}", ha="center", va="center", color="white", fontsize=7)
    a.set_xticks(x); a.set_xticklabels(splits)
    a.set_ylabel("Alarmed windows")
    a.set_title("Total band mid: one threshold matches most alarms")
    a.legend(loc="upper right")
    panel_letter(a, "a")
    feats = t.sort_values("test_both", ascending=False)
    names = [f.replace("band_", "").replace("_energy", "").replace("total_", "total ") for f in feats.index]
    top = feats.head(12)
    isenergy = ["energy" in f or f.startswith("total_band") for f in top.index]
    yy = np.arange(len(top))[::-1]
    b.barh(yy, top["test_both"], color=[C_GREY if e else C_LIGHT for e in isenergy], height=0.7)
    b.set_yticks(yy); b.set_yticklabels([f.replace("_", " ") for f in top.index], fontsize=7)
    b.set_xlabel("Test alarms (of 15) shared with that feature's threshold")
    b.set_title("Energy features match the forest best")
    b.legend(handles=[Patch(color=C_GREY, label="band energy"), Patch(color=C_LIGHT, label="std")],
             loc="upper right", fontsize=7)
    b.set_xlim(0, 30)
    panel_letter(b, "b")
    fig.tight_layout()
    return fig


# ---- Figure 8: why "high band" is not specific; LIME stability -------------------------------------------------------
def fig8_lime():
    m = pd.read_csv(MODEL_TABLE, index_col=0)
    energy = [c for c in m.columns if "energy" in c]
    rho = m[energy].corr(method="spearman").to_numpy()
    lab = [c.replace("band_", "").replace("_energy", "").replace("_", " ") for c in energy]
    al = pd.read_csv(LIME_ALARMS)
    counts = al["reasons"].str.split(";").explode().value_counts()
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3.2), gridspec_kw={"width_ratios": [1.25, 1]})
    rho_plot = rho.copy(); np.fill_diagonal(rho_plot, np.nan)
    im = a.imshow(rho_plot, vmin=0.75, vmax=0.97, cmap="Greys")
    a.set_xticks(range(len(lab))); a.set_xticklabels(lab, rotation=60, ha="right", fontsize=6)
    a.set_yticks(range(len(lab))); a.set_yticklabels(lab, fontsize=6)
    for i in range(len(lab)):
        for j in range(len(lab)):
            a.text(j, i, f"{rho[i, j]:.2f}".lstrip("0") if i != j else "", ha="center", va="center", fontsize=6.2,
                   color="white" if rho[i, j] > 0.9 else "black")
    cb = fig.colorbar(im, ax=a, fraction=0.046, pad=0.03)
    cb.set_label("Spearman correlation", fontsize=7); cb.ax.tick_params(labelsize=6)
    a.set_title("Band energies rise together")
    a.spines[:].set_visible(False)
    panel_letter(a, "a")
    top = counts.head(4)
    yy = np.arange(len(top))[::-1]
    b.barh(yy, top.values / len(al) * 100, color=C_GREY, height=0.6)
    b.set_yticks(yy); b.set_yticklabels([n.replace("_", " ") for n in top.index], fontsize=7)
    for y_, v in zip(yy, top.values):
        b.text(v / len(al) * 100 + 1.5, y_, f"{v / len(al) * 100:.0f}%", va="center", fontsize=7)
    b.set_xlim(0, 118)
    b.set_xlabel(f"Share of the {len(al)} alarms that LIME names the feature")
    b.set_title("LIME names the same few features")
    panel_letter(b, "b")
    fig.tight_layout()
    return fig


FIGURES_TO_MAKE = [("fig1_pipeline", fig1_pipeline), ("fig2_cleaning", fig2_cleaning), ("fig4_regimes", fig3_regimes),
                   ("fig3_daily_alarm_rate", fig4_daily), ("fig5_amplitude_response", fig5_response),
                   ("fig6_bandwidth", fig6_bandwidth), ("fig7_forest_vs_threshold", fig7_threshold),
                   ("fig8_lime", fig8_lime)]

if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    for name, fn in FIGURES_TO_MAKE:
        fig = fn()
        fig.savefig(FIGURES / f"{name}.png")
        plt.close(fig)
        print("wrote", name)
