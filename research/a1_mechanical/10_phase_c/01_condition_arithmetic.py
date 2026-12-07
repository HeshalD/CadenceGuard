"""Phase C (offline slice): what can be said about Condition A (raw) against Condition B (gated)
without a parallel field run, a pump log or logged events?

Phase C of the plan runs Condition A (raw transmission) and Condition B (gated pipeline) in parallel on the
same pumps and measures bandwidth, latency and anomaly-detection performance against logged field events.
None of the three can be measured here: no second condition has run, no latency was logged and no event
log exists. What can be done on paper and on the exported data:

  C1 Bytes. Put numbers on the two conditions with the message sizes of step 4a, and show the bound that
     holds however many alarms occur. Reference: arithmetic from firmware constants (step 4a).
  C2 Events. How many logged events does a recall claim need, and how many alarms per day does the
     current detector raise? Reference: the exact binomial (Clopper-Pearson) interval.
  C3 Field robustness. How often did the node's messages stop arriving? Reference: the 30 s cadence.
  C4 Latency. Not computed. The measurement protocol is in PHASE_C_METHOD.md.

What this cannot show: which condition detects more, how long the node takes, or whether any alarm is a
real event. Those need the field run.
"""
import importlib.util
import math
import platform
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
from scipy.stats import beta

from paths import BANDWIDTH_DIR, BANDWIDTH_SCRIPT, FLAGGED_V2, IF_SCORES, MODEL_TABLE, RESULTS

SECONDS_PER_DAY = 86_400
TELEMETRY_INTERVAL_S = 30
CAPTURE_INTERVAL_S = 300
MSGS_DAY = SECONDS_PER_DAY // TELEMETRY_INTERVAL_S           # 2,880
CAPS_DAY = SECONDS_PER_DAY // CAPTURE_INTERVAL_S             # 288
GATE_PERCENTILE = 99.0                                       # as step 3
THRESHOLD_PERCENTILE = 99.0                                  # as step 2
TARGET_FIGURE = 0.8551                                       # 85.51% in the proposal (a literature figure); only a reference line
CONF = 0.95                                                  # one-sided lower bound / two-sided interval level
GAP_LIMIT_S = 35                                             # as step 2b: a gap above this is a missed message
GAP_BINS = (35, 65, 300, 3600)                               # seconds
MAIN_START_UTC = pd.Timestamp("2026-11-01 18:30", tz="UTC")  # 2026-11-02 00:00 UTC+05:30


def load_bandwidth_module():
    """Load step 4a's functions without letting its `paths` module clash with this folder's."""
    saved = sys.modules.pop("paths", None)
    sys.path.insert(0, str(BANDWIDTH_DIR))
    try:
        spec = importlib.util.spec_from_file_location("bw_message_sizes", BANDWIDTH_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(BANDWIDTH_DIR))
        sys.modules.pop("paths", None)
        if saved is not None:
            sys.modules["paths"] = saved
    return mod


def human(n: float) -> str:
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if n >= div:
            return f"{n / div:,.2f} {unit}"
    return f"{n:,.2f} B"


def cp_interval(k: int, n: int, level: float = CONF):
    """Two-sided exact (Clopper-Pearson) interval for a share k / n."""
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a, k + 1, n - k))
    return lo, hi


def recall_lower_bound(detected: int, n: int, level: float = CONF) -> float:
    """One-sided exact lower bound of recall when `detected` of `n` logged events were detected."""
    return 0.0 if detected == 0 else float(beta.ppf(1 - level, detected, n - detected + 1))


def min_events(misses: int, target: float, level: float = CONF) -> int:
    n = misses + 1
    while recall_lower_bound(n - misses, n, level) < target:
        n += 1
    return n


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    bw = load_bandwidth_module()
    wide = pd.read_csv(bw.WIDE_FILE, dtype=str, keep_default_na=False)
    wide["time"] = pd.to_datetime(wide["time_utc"], format="ISO8601", utc=True)
    wide = wide[wide["time"] >= bw.MAIN_START_UTC].drop(columns="time").reset_index(drop=True)
    sizes = bw.telemetry_sizes(wide)                       # exactly as step 4a
    tele_lo = float(sizes["lower"][1].mean())
    tele_hi = float(sizes["upper"][1].mean())
    cap_msgs, cap_wire = bw.raw_capture_bytes()
    s4 = float(bw.continuous_raw_bytes_per_day())
    s2 = (MSGS_DAY * tele_lo, MSGS_DAY * tele_hi)
    s1 = (s2[0] + CAPS_DAY * cap_wire, s2[1] + CAPS_DAY * cap_wire)

    table = pd.read_csv(MODEL_TABLE, index_col=0, keep_default_na=False, na_values=[""])
    split = table["split"].astype(str)
    gate_thr = np.percentile(table.loc[split == "train", "total_std"], GATE_PERCENTILE)
    scores = pd.read_csv(IF_SCORES)
    thr = np.percentile(scores.loc[scores["split"] == "tune", "score"], THRESHOLD_PERCENTILE)
    triggers = {}
    for s in ("train", "tune", "test"):
        n = int((split == s).sum())
        sc = scores[scores["split"] == s]
        triggers[s] = {"n": n, "gate": int((table.loc[split == s, "total_std"] > gate_thr).sum()),
                       "alarm": int((sc["score"] > thr).sum()), "n_scored": len(sc)}

    out = ["# Phase C (offline slice): Condition A against Condition B, what can be shown without a field run", "",
           "Regimes and alarms describe sensor readings. They are NOT pump states or faults (no pump log, no event log exists).", "",
           "## Environment",
           f"- Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}, scipy {scipy.__version__}",
           f"- Message sizes from step 4a (`04_bandwidth`): telemetry {tele_lo:,.0f} to {tele_hi:,.0f} B on the wire (mean per message), raw capture {cap_wire:,} B in {cap_msgs} MQTT messages; "
           f"{MSGS_DAY:,} telemetry messages and {CAPS_DAY} captures per full day", ""]

    # ---- C1 bytes ------------------------------------------------------------------------------------------
    out += ["## C1. Bytes per day and per hour, Condition A against Condition B", "",
            "The proposal defines Condition A as raw transmission at a fixed rate and Condition B as the gated pipeline that sends compact triggers and feature vectors. "
            "Step 4a measured candidates for each (all estimates, nothing measured on the wire):", "",
            "| Name | What is sent | Bytes per day (lower to upper) | Per hour (mid) |", "|---|---|---:|---:|",
            f"| A-continuous (S4) | every channel continuously at full rate | {human(s4)} | {human(s4 / 24)} |",
            f"| A-as-deployed (S1) | telemetry every 30 s plus a raw capture every 5 min | {human(s1[0])} to {human(s1[1])} | {human(sum(s1) / 48)} |",
            f"| B-features (S2) | telemetry (feature vectors) every 30 s, no raw capture | {human(s2[0])} to {human(s2[1])} | {human(sum(s2) / 48)} |"]
    for s in ("train", "tune", "test"):
        share = triggers[s]["gate"] / triggers[s]["n"]
        lo, hi = MSGS_DAY * share * tele_lo, MSGS_DAY * share * tele_hi
        out.append(f"| B-gated (S3), Tier 0 gate, {s} messages | one telemetry message only when total_std is above {gate_thr:.4f} g | {human(lo)} to {human(hi)} | {human((lo + hi) / 48)} |")
    out += ["", "Which of these is the proposal's Condition A or B is a declared choice (D): the proposal text does not say. "
            "The proposal's target of about 1000 times less bandwidth matches A-continuous against B-features (the ratio below), not A-as-deployed.", "",
            "### Reduction factors (ratio of bytes per day; range over the lower and upper size estimates)", "",
            "| A | B | Factor |", "|---|---|---:|",
            f"| A-continuous | B-features | {s4 / s2[1]:,.0f} to {s4 / s2[0]:,.0f} |",
            f"| A-as-deployed | B-features | {s1[0] / s2[1]:,.1f} to {s1[1] / s2[0]:,.1f} |"]
    for s in ("train", "tune", "test"):
        share = triggers[s]["gate"] / triggers[s]["n"]
        if share > 0:
            lo, hi = MSGS_DAY * share * tele_lo, MSGS_DAY * share * tele_hi
            out.append(f"| A-continuous | B-gated on {s} messages | {s4 / hi:,.0f} to {s4 / lo:,.0f} |")
            out.append(f"| A-as-deployed | B-gated on {s} messages | {s1[0] / hi:,.0f} to {s1[1] / lo:,.0f} |")
    out += ["", "### The bound that holds whatever the alarm rate", "",
            f"B-gated sends at most one telemetry message per 30 s, so its bytes per day can never exceed B-features ({human(s2[0])} to {human(s2[1])}). "
            f"The reduction factor against A-continuous is therefore at least {s4 / s2[1]:,.0f} and against A-as-deployed at least {s1[0] / s2[1]:,.1f}, even if every window raised a trigger. "
            "If a trigger also released a raw capture, at most one capture per 5 min is possible, so the bytes per day could never exceed A-as-deployed.", "",
            "### Bytes per hour as a function of the share of windows that trigger (B-gated, one telemetry message per trigger)", "",
            "| Share of 30 s windows that trigger | Observed as | Bytes per hour (lower to upper) |", "|---:|---|---:|"]
    rows_share = []
    for s in ("test", "tune", "train"):
        rows_share.append((triggers[s]["gate"] / triggers[s]["n"], f"Tier 0 gate on {s} messages"))
    for s in ("test", "tune", "train"):
        rows_share.append((triggers[s]["alarm"] / triggers[s]["n_scored"], f"step 2 forest alarm on {s} messages"))
    rows_share.append((1.0, "worst case: every window"))
    for share, label in sorted(rows_share):
        lo, hi = (3600 // TELEMETRY_INTERVAL_S) * share * tele_lo, (3600 // TELEMETRY_INTERVAL_S) * share * tele_hi
        out.append(f"| {share:.2%} | {label} | {human(lo)} to {human(hi)} |")
    out += ["", "A sends the same bytes in a quiet hour and in an alarm hour (fixed rate). B-gated sends more in an alarm hour, up to the B-features figure. "
            "Shares are shares of messages that passed cleaning; the deployed node would see every window, and windows that failed the vibration checks (about 61% of main-period messages) are assumed to behave like passed ones (D, as step 4a).", ""]

    # ---- C2 events -----------------------------------------------------------------------------------------
    out += ["## C2. Logged events: how many are needed, and what the detector raises now", "",
            "Recall = logged events that had an alarm in the matching window divided by logged events. The matching window is a declared choice to fix before any data is read (D, open). "
            "With an informal log, an alarm that matches no logged event is **unconfirmed**, not false: an event may have gone unlogged. Precision is therefore not defined by an informal log; "
            "the count of unconfirmed alarms per day is.", "",
            f"Lower {CONF:.0%} bound of recall (one-sided, exact binomial) when all but `misses` of n logged events had an alarm:", "",
            "| Logged events n | 0 missed | 1 missed | 2 missed |", "|---:|---:|---:|---:|"]
    ns = (5, 10, 15, 20, 25, 30, 40, 60)
    lb_rows = []
    for n in ns:
        vals = [recall_lower_bound(n - m, n) if n > m else float("nan") for m in (0, 1, 2)]
        lb_rows.append({"n": n, "miss0": vals[0], "miss1": vals[1], "miss2": vals[2]})
        out.append(f"| {n} | " + " | ".join(f"{v:.1%}" for v in vals) + " |")
    pd.DataFrame(lb_rows).to_csv(RESULTS / "recall_lower_bounds.csv", index=False)
    need = {m: min_events(m, TARGET_FIGURE) for m in (0, 1, 2)}
    out += ["", f"Smallest number of logged events for which the lower bound reaches {TARGET_FIGURE:.2%} (the proposal's literature figure; it is an accuracy figure, and accuracy is not defined without a labelled negative class, so it is used only as a reference line for recall): "
            f"{need[0]} events if none is missed, {need[1]} if one is missed, {need[2]} if two are missed.", "",
            "Alarms the step 2 detector raised on the exported days (all-regime forest, threshold = 99th percentile of tune scores, nothing here is a confirmed event):", "",
            "| Split | Messages scored | Alarms | Share (95% interval) | Alarms per full day of 2,880 messages (95% interval) |", "|---|---:|---:|---|---|"]
    alarm_rows = []
    for s in ("train", "tune", "test"):
        k, n = triggers[s]["alarm"], triggers[s]["n_scored"]
        lo, hi = cp_interval(k, n)
        alarm_rows.append({"split": s, "n": n, "alarms": k, "share": k / n, "lo": lo, "hi": hi,
                           "per_day": MSGS_DAY * k / n, "per_day_lo": MSGS_DAY * lo, "per_day_hi": MSGS_DAY * hi})
        out.append(f"| {s} | {n:,} | {k} | {k / n:.2%} ({lo:.2%} to {hi:.2%}) | {MSGS_DAY * k / n:.1f} ({MSGS_DAY * lo:.1f} to {MSGS_DAY * hi:.1f}) |")
    pd.DataFrame(alarm_rows).to_csv(RESULTS / "alarms_per_day.csv", index=False)
    out += ["", "The train row is in-sample. The threshold is set on the tune days, so the tune row is 1% by design.", ""]

    # ---- C3 connectivity -----------------------------------------------------------------------------------
    fl = pd.read_csv(FLAGGED_V2, usecols=["time_utc", "in_main_period", "split"])
    fl["t"] = pd.to_datetime(fl["time_utc"], format="ISO8601", utc=True)
    fl = fl[fl["t"] >= MAIN_START_UTC].sort_values("t").reset_index(drop=True)
    gaps = fl["t"].diff().dt.total_seconds()
    span = (fl["t"].iloc[-1] - fl["t"].iloc[0]).total_seconds()
    normal = gaps[gaps <= GAP_LIMIT_S]
    edges = (0,) + GAP_BINS + (float("inf"),)
    labels = ["up to 35 s (normal)", "35 s to 65 s (about one message missing)", "65 s to 5 min", "5 min to 1 h", "over 1 h"]
    out += ["## C3. Field robustness: gaps between consecutive messages", "",
            f"Messages in the main period: {len(fl):,}, from {fl['t'].iloc[0].tz_convert('Asia/Colombo'):%Y-%m-%d %H:%M} to {fl['t'].iloc[-1].tz_convert('Asia/Colombo'):%Y-%m-%d %H:%M} (UTC+05:30), span {span / 86400:.2f} days. "
            f"Normal gap: median {normal.median():.2f} s, 99th percentile {normal.quantile(.99):.2f} s.", "",
            "| Gap between consecutive messages | Count | Time in these gaps | Share of the span |", "|---|---:|---:|---:|"]
    gap_rows = []
    for lo, hi, lab in zip(edges[:-1], edges[1:], labels):
        sel = gaps[(gaps > lo) & (gaps <= hi)]
        extra = float((sel - normal.median()).clip(lower=0).sum()) if lo >= GAP_LIMIT_S else float("nan")
        gap_rows.append({"class": lab, "count": len(sel), "seconds": float(sel.sum()), "share_of_span": float(sel.sum()) / span})
        out.append(f"| {lab} | {len(sel):,} | {sel.sum() / 3600:.2f} h | {sel.sum() / span:.1%} |")
    pd.DataFrame(gap_rows).to_csv(RESULTS / "gap_classes.csv", index=False)
    missed = gaps[gaps > GAP_LIMIT_S]
    lost_time = float((missed - normal.median()).sum())
    out += ["", f"Gaps above {GAP_LIMIT_S} s: {len(missed):,}; time without a message (gap minus one normal interval): {lost_time / 3600:.2f} h, {lost_time / span:.1%} of the span.", "",
            "Five longest gaps (local time):", "", "| Start | End | Length |", "|---|---|---:|"]
    top = gaps.nlargest(5)
    for i in top.index:
        a, b = fl["t"].iloc[i - 1].tz_convert("Asia/Colombo"), fl["t"].iloc[i].tz_convert("Asia/Colombo")
        out.append(f"| {a:%Y-%m-%d %H:%M} | {b:%Y-%m-%d %H:%M} | {top[i] / 3600:.2f} h |")
    fl["day"] = (fl["t"] + pd.Timedelta(hours=5.5)).dt.strftime("%m-%d")
    local_days = pd.date_range((fl["t"].iloc[0] + pd.Timedelta(hours=5.5)).normalize().tz_localize(None),
                               (fl["t"].iloc[-1] + pd.Timedelta(hours=5.5)).normalize().tz_localize(None), freq="D")
    all_days = pd.Index(local_days.strftime("%m-%d"), name="day")
    split_of_day = {d: ("train" if d <= "11-18" else "tune" if d <= "11-22" else "test") for d in all_days}   # whole local days, step 1b
    day = fl.groupby("day").agg(messages=("t", "size")).reindex(all_days, fill_value=0)
    day["split"] = [split_of_day[d] for d in day.index]
    day["coverage"] = (day["messages"] / MSGS_DAY).clip(upper=1.0)
    day.reset_index().to_csv(RESULTS / "daily_message_coverage.csv", index=False)
    out += ["", f"Messages per local day as a share of a full day (2,880), over all {len(day)} local days of the span including days with no message: median {day['coverage'].median():.1%}, "
            f"{int((day['messages'] == 0).sum())} days with no message ({', '.join(day.index[day['messages'] == 0])}), {int((day['coverage'] < 0.5).sum())} days below 50%, highest {day['coverage'].max():.1%}. The timestamps are the times stored in InfluxDB; whether they are the node's or the Pi's clock is not known here.", "",
            "The export has no `seq` or `up_s` counters, so lost messages cannot be told apart from node reboots, and the time between publishing and storing cannot be measured.", ""]
    (RESULTS / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---- figure ------------------------------------------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
                         "savefig.bbox": "tight", "axes.titlelocation": "left", "xtick.labelsize": 7, "ytick.labelsize": 7,
                         "axes.titlesize": 9, "axes.labelsize": 8})
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(7.2, 3.1), gridspec_kw={"width_ratios": [1.25, 1, 1.1], "wspace": 0.75})
    items = [("A-continuous", s4, "#6b6b6b"), ("A-as-deployed", sum(s1) / 2, "#6b6b6b"), ("B-features", sum(s2) / 2, "#d98e04")]
    for s in ("train", "tune", "test"):
        share = triggers[s]["gate"] / triggers[s]["n"]
        items.append((f"B-gated, {s}", MSGS_DAY * share * (tele_lo + tele_hi) / 2, "#d98e04"))
    ypos = np.arange(len(items))[::-1]
    for y, (lab, val, col) in zip(ypos, items):
        a.barh(y, val, color=col, height=0.62)
        a.text(val * 1.35, y, human(val), va="center", fontsize=6.5)
    a.set_xscale("log")
    a.set_xlim(1e3, 2e11)
    a.set_yticks(ypos)
    a.set_yticklabels([i[0] for i in items], fontsize=7)
    a.set_xlabel("Bytes per day (log scale)")
    a.set_title("Condition A against B,\nbytes per day")
    a.text(-0.62, 1.2, "a", transform=a.transAxes, fontsize=10, fontweight="bold")

    grid = np.arange(5, 61)
    for m, col, lab in ((0, "#2f4b6e", "none missed"), (1, "#6f8fb8", "1 missed"), (2, "#b4c6de", "2 missed")):
        ys = [recall_lower_bound(n - m, n) * 100 if n > m else np.nan for n in grid]
        b.plot(grid, ys, color=col, lw=1.4, label=lab)
    b.axhline(TARGET_FIGURE * 100, color="#6b6b6b", ls="--", lw=0.8)
    b.text(5.8, TARGET_FIGURE * 100 + 1.2, "85.51%", ha="left", va="bottom", fontsize=6, color="#6b6b6b")
    b.set_xlim(5, 61)
    b.set_ylim(0, 100)
    b.set_xlabel("Logged events")
    b.set_ylabel("Lower 95% bound of recall (%)")
    b.set_title("Events needed for a\nrecall claim")
    b.legend(fontsize=6, frameon=False, loc="lower right")
    b.text(-0.42, 1.2, "b", transform=b.transAxes, fontsize=10, fontweight="bold")

    cols = {"train": "#4c72b0", "tune": "#2a9d8f", "test": "#8172b3"}
    xs = np.arange(len(day))
    c.bar(xs, day["coverage"] * 100, color=[cols[s] for s in day["split"]], width=0.8)
    c.set_xticks(xs[::2])
    c.set_xticklabels(day.index[::2], rotation=60, ha="right", fontsize=6)
    c.set_ylim(0, 118)
    c.set_yticks([0, 20, 40, 60, 80, 100])
    c.set_ylabel("Messages received (% of 2,880)")
    c.set_title("Messages that arrived,\nper local day")
    from matplotlib.patches import Patch
    c.legend(handles=[Patch(color=cols[sp], label=sp) for sp in ("train", "tune", "test")], fontsize=6, frameon=False,
             loc="upper center", bbox_to_anchor=(0.5, 1.02), ncol=3, handlelength=1.0, columnspacing=1.0)
    c.text(-0.42, 1.2, "c", transform=c.transAxes, fontsize=10, fontweight="bold")
    fig.savefig(RESULTS / "fig_c1_conditions.png")
    plt.close(fig)
    print("\n".join(out))


if __name__ == "__main__":
    main()
