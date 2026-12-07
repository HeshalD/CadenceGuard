"""Phase A: do the bearing fault frequencies fit one bearing, and can the A1 accelerometer path see them?

Inputs (declared, not derived by us):
  * BEARING_TABLE : fault frequencies and harmonics supplied by the project owner (output of a web
    bearing-frequency calculator, SKF 6316 preset).
  * NAMEPLATE     : motor nameplate photo supplied by the project owner (WAT 280M4C-40-KI-H, 2016):
    bearings DE 6316 C3 and NDE 6316 C3, 50 Hz, 1485 min^-1 (rated speed), 90 kW. The accelerometer is
    on the motor (owner). The owner reports that NWSDB runs the motor at a fixed speed (not verified).
  * GEOMETRY      : 80 x 170 x 39 mm (SKF 6316 product page, supplied PDF) gives pitch diameter 125 mm by
    arithmetic; 8 balls of 28.575 mm from the NSK datasheet for 6316C3 (the SKF page does not list them).
    Contact angle 0 degrees is a declared choice (deep groove ball bearing).
  * FIRMWARE      : constants read from the firmware source (config.h, feature_config.h,
    mpu6050_fifo.h, a1_features.h): 1,000 Hz accelerometer sampling, 1.5 s window (1,500 samples),
    FFT zero-padded to 2,048 points, Hann window, three band energies = equal thirds of 0..Nyquist,
    accelerometer low-pass filter setting "bandwidth 184 Hz" (a comment in mpu6050_fifo.h).

Four questions (each with a stated reference):
  1. Internal consistency: assuming standard ball-bearing relations, do the four fundamentals and the
     harmonic columns fit ONE bearing (integer ball count, one shaft speed)? Reference: arithmetic.
  2. Band mapping: which of the three firmware bands holds each frequency? Reference: band edges.
  3. Resolution: which pairs of lines are closer than the window can separate? Reference: the Hann
     window main lobe (full width 4 / window length) and the bin spacing.
  4. What the data say about those bands: share of accelerometer energy in each band, by regime and
     split (from the 22-feature model table: the total_band_* columns).

Added question 0: do the four fundamentals computed from the nameplate geometry at the rated speed
reproduce the supplied table, and how far do the lines move between the rated speed and the 1500 rpm
synchronous speed of a 4-pole 50 Hz motor (the upper limit of motoring speed)?

What this cannot show: that the true running speed is the rated speed, that the table belongs to the
bearing that is actually fitted (the plate lists the bearing; it is not read from the bearing itself),
or that the pump has any fault.
No spectrum is in the export, so no fault line is looked for in data.
"""
import json
import platform
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from paths import MODEL_TABLE, REGIMES_SUMMARY, RESULTS

# ---- declared inputs ------------------------------------------------------------------------------
BEARING_TABLE = {                     # Hz: fundamental, 2nd harmonic, 3rd harmonic (as supplied, 1 decimal)
    "BPFO (outer race)": (76.4, 152.7, 229.1),
    "BPFI (inner race)": (121.6, 243.3, 364.9),
    "BSF (ball spin)": (51.3, 102.6, 153.9),
    "FTF (cage)": (9.5, 19.1, 28.6),
}
N_BALLS = 8                           # NSK datasheet, 6316C3
BALL_D_MM = 28.575                    # NSK datasheet, 6316C3 (1 1/8 in)
BORE_MM, OUTER_MM = 80.0, 170.0       # SKF 6316 product page
PITCH_D_MM = (BORE_MM + OUTER_MM) / 2.0   # 125 mm, arithmetic
CONTACT_DEG = 0.0                     # declared choice (D)
RATED_RPM = 1485.0                    # nameplate, 50 Hz
SYNC_RPM = 1500.0                     # 120 x 50 / 4 poles: upper limit of motoring speed
FS = 1000.0                           # accelerometer sampling rate, Hz (config.h)
N_SAMPLES = 1500                      # 1.5 s window (feature_config.h)
N_FFT = 2048                          # next power of two (a1_features.h nextPow2)
DLPF_HZ = 184.0                       # accelerometer bandwidth setting (mpu6050_fifo.h comment)
NYQUIST = FS / 2.0
BAND_EDGES = (NYQUIST / 3.0, 2.0 * NYQUIST / 3.0)   # 166.7 Hz and 333.3 Hz (a1_features.h bands())
WINDOW_S = N_SAMPLES / FS
HANN_MAINLOBE_FULL_HZ = 4.0 / WINDOW_S              # full width of the Hann main lobe
BIN_SPACING_HZ = FS / N_FFT
RESOLUTION_HZ = 1.0 / WINDOW_S


def band_of(f: float) -> str:
    return "low" if f < BAND_EDGES[0] else "mid" if f < BAND_EDGES[1] else "high"


def bearing_lines(fr: float) -> dict:
    """Standard ball bearing fundamentals (Hz) from geometry and shaft frequency fr (Hz)."""
    x = BALL_D_MM / PITCH_D_MM * np.cos(np.radians(CONTACT_DEG))
    return {
        "BPFO": N_BALLS / 2.0 * fr * (1.0 - x),
        "BPFI": N_BALLS / 2.0 * fr * (1.0 + x),
        "BSF": PITCH_D_MM / (2.0 * BALL_D_MM) * fr * (1.0 - x ** 2),
        "FTF": fr / 2.0 * (1.0 - x),
    }


def main() -> None:
    names = list(BEARING_TABLE)
    # ---- 0. geometry and nameplate speed -----------------------------------------------------------
    fr_rated = RATED_RPM / 60.0
    fr_sync = SYNC_RPM / 60.0
    g_rated, g_sync = bearing_lines(fr_rated), bearing_lines(fr_sync)
    x_geo = BALL_D_MM / PITCH_D_MM * np.cos(np.radians(CONTACT_DEG))
    geo_rows = []
    for key in ("BPFO", "BPFI", "BSF", "FTF"):
        tab = next(v[0] for n, v in BEARING_TABLE.items() if n.startswith(key))
        geo_rows.append((key, g_rated[key], tab, g_rated[key] - tab, g_sync[key], g_sync[key] - g_rated[key]))
    gap_rated = 3 * g_rated["BSF"] - 2 * g_rated["BPFO"]     # BSF 3rd minus BPFO 2nd
    gap_sync = 3 * g_sync["BSF"] - 2 * g_sync["BPFO"]
    # ---- 1. consistency -----------------------------------------------------------------------------
    refined = {}
    rows_h = []
    for name, (f1, f2, f3) in BEARING_TABLE.items():
        est = np.array([f1, f2 / 2.0, f3 / 3.0])
        refined[name] = float(est.mean())
        rows_h.append((name, f1, f2, 2 * f1, f3, 3 * f1, est.max() - est.min()))
    bpfo, bpfi, bsf, ftf = (refined[n] for n in names)
    # BPFO + BPFI = n * fr ; BPFO = n * FTF  (ball bearing, any contact angle)
    n_from_ratio = bpfo / ftf
    fr_candidates = {}
    for n in range(4, 25):
        fr = (bpfo + bpfi) / n
        err_ratio = abs(bpfo / ftf - n)
        fr_candidates[n] = (fr, err_ratio)
    n_best = min(fr_candidates, key=lambda n: fr_candidates[n][1])
    fr = (bpfo + bpfi) / n_best
    x = 1.0 - 2.0 * ftf / fr                      # d/D*cos(theta)
    bsf_pred = fr / (2.0 * x) * (1.0 - x ** 2)    # contact angle 0 assumed
    # alternative: fr from BPFO alone with that n
    fr_alt = bpfo / (n_best * (1 - x) / 2.0)
    shaft_harm = [(k, k * fr_rated) for k in range(1, 9)]
    near = []
    for name in names:
        for h, f in zip((1, 2, 3), BEARING_TABLE[name]):
            k = round(f / fr_rated)
            if k >= 1:
                near.append((name, h, f, k, abs(f - k * fr_rated)))

    # ---- 2. band mapping ------------------------------------------------------------------------------
    mapping = []
    for name, vals in BEARING_TABLE.items():
        for h, f in zip((1, 2, 3), vals):
            mapping.append((name, h, f, band_of(f), f > DLPF_HZ))

    # ---- 3. resolution ----------------------------------------------------------------------------------
    allf = [(name, h, f) for name, vals in BEARING_TABLE.items() for h, f in zip((1, 2, 3), vals)]
    close = []
    for i in range(len(allf)):
        for j in range(i + 1, len(allf)):
            d = abs(allf[i][2] - allf[j][2])
            if d < HANN_MAINLOBE_FULL_HZ and allf[i][0] != allf[j][0]:
                close.append((allf[i], allf[j], d))
    shaft_close = [r for r in near if r[4] < HANN_MAINLOBE_FULL_HZ]

    # ---- 4. data: energy share per band ---------------------------------------------------------------------
    m = pd.read_csv(MODEL_TABLE, index_col=0, keep_default_na=False, na_values=[""])
    split = m["split"].astype(str)
    cfg = json.loads(re.search(r"```json\n(.*?)```", REGIMES_SUMMARY.read_text(encoding="utf-8"), re.S).group(1))
    limits = cfg["regime_limits_g"]
    regime = np.digitize(m["std_max"].to_numpy(), limits)       # largest axis std = std_max
    tot = m[["total_band_low", "total_band_mid", "total_band_high"]].to_numpy()
    share = tot / tot.sum(axis=1, keepdims=True)

    def summarise(mask):
        s = share[mask]
        q = lambda p, j: np.percentile(s[:, j], p)
        return [int(mask.sum())] + [f"{q(50, j):.1%} ({q(10, j):.1%} to {q(90, j):.1%})" for j in range(3)]

    data_rows = [("all passed windows", *summarise(np.ones(len(m), bool)))]
    for r in range(4):
        data_rows.append((f"regime R{r}", *summarise(regime == r)))
    for s in ("train", "tune", "test"):
        data_rows.append((f"split {s}", *summarise((split == s).to_numpy())))
    alarms_note = None

    # ---- report ---------------------------------------------------------------------------------------------
    o = ["# Phase A: bearing frequencies and frequency coverage", "",
         "The frequency table was supplied by the project owner (web calculator, SKF 6316 preset). The bearing "
         "designation (6316 C3 at both ends) and the rated speed (1485 min^-1) were read by the project owner from the motor "
         "nameplate (photo supplied); the accelerometer is on the motor.", "",
         "## Environment", f"- Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}", "",
         "## Firmware constants used (read from the source)",
         f"- Accelerometer sampling {FS:.0f} Hz, Nyquist {NYQUIST:.0f} Hz, window {N_SAMPLES} samples = {WINDOW_S:.1f} s, FFT {N_FFT} points (zero-padded), Hann window",
         f"- Three band energies = equal thirds of 0 to Nyquist: low 0 to {BAND_EDGES[0]:.1f} Hz, mid {BAND_EDGES[0]:.1f} to {BAND_EDGES[1]:.1f} Hz, high {BAND_EDGES[1]:.1f} to {NYQUIST:.0f} Hz",
         f"- Accelerometer low-pass setting: bandwidth {DLPF_HZ:.0f} Hz (comment in mpu6050_fifo.h; the filter's real roll-off was not measured)",
         f"- Frequency resolution 1 / window = {RESOLUTION_HZ:.2f} Hz; bin spacing {BIN_SPACING_HZ:.3f} Hz (zero-padding interpolates, it adds no resolution); Hann main lobe full width {HANN_MAINLOBE_FULL_HZ:.2f} Hz", "",
         "## 0. Does the nameplate geometry reproduce the table?", "",
         f"Inputs: {N_BALLS} balls of {BALL_D_MM} mm (NSK datasheet, 6316C3), pitch diameter {PITCH_D_MM:.0f} mm (= (80 + 170) / 2, SKF page), "
         f"contact angle {CONTACT_DEG:.0f} degrees (declared), shaft {fr_rated:.2f} Hz ({RATED_RPM:.0f} rpm, nameplate). d/D x cos(angle) = {x_geo:.4f}.", "",
         "| Line | Computed at 1485 rpm (Hz) | Table (Hz) | Computed minus table | Computed at 1500 rpm (Hz) | Shift, 1485 to 1500 rpm (Hz) |",
         "|---|---:|---:|---:|---:|---:|"] + [
         f"| {r[0]} | {r[1]:.2f} | {r[2]} | {r[3]:+.2f} | {r[4]:.2f} | {r[5]:+.2f} |" for r in geo_rows] + ["",
         f"BSF 3rd minus BPFO 2nd: {gap_rated:.2f} Hz at 1485 rpm, {gap_sync:.2f} Hz at 1500 rpm. Both lines scale with speed, so the gap stays near 1.2 Hz.",
         "1500 rpm is the synchronous speed of a 4-pole 50 Hz motor, the upper limit of motoring speed (arithmetic: 120 x 50 / 4). "
         "The nameplate 1485 rpm is the rated speed at full load; the speed at lighter load lies between the two. The owner reports NWSDB runs the motor at a fixed speed; this was not verified in the data.", "",
         "## 1. Is the table internally consistent?", "",
         "Harmonic columns against multiples of the fundamental (Hz):", "",
         "| Frequency | Value | 2nd (table) | 2 x value | 3rd (table) | 3 x value | Spread of the three estimates of the fundamental |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows_h:
        o.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]:.1f} | {r[4]} | {r[5]:.1f} | {r[6]:.2f} |")
    o += ["", "Refined fundamentals (mean of value, 2nd / 2, 3rd / 3), Hz: " +
          ", ".join(f"{n.split()[0]} {refined[n]:.2f}" for n in names), "",
          "Ball bearing relations used: BPFO + BPFI = n x fr and BPFO = n x FTF (n balls, fr shaft rotation frequency).", "",
          f"- BPFO / FTF = {n_from_ratio:.2f}, closest integer ball count n = {n_best}",
          f"- fr = (BPFO + BPFI) / n = {fr:.2f} Hz = {fr * 60:.0f} rpm",
          f"- From FTF = fr / 2 x (1 - x): x = d/D x cos(contact angle) = {x:.3f}",
          f"- Predicted BSF = fr / (2x) x (1 - x^2) = {bsf_pred:.2f} Hz (contact angle 0 assumed) against the table's {bsf:.2f} Hz: difference {abs(bsf_pred - bsf):.2f} Hz ({abs(bsf_pred - bsf) / bsf:.1%})",
          f"- fr from BPFO alone with the same n and x: {fr_alt:.2f} Hz (difference {abs(fr_alt - fr):.2f} Hz)", "",
          "This says the four fundamentals are consistent with a single ball bearing of this ball count at this speed. "
          "The ball count and speed inferred here from the table agree with the nameplate speed and the NSK ball count of section 0. This section is now only a cross-check.", "",
          "## 2. Which firmware band holds each frequency?", "",
          "| Frequency | Harmonic | Hz | Firmware band | Above the 184 Hz filter setting? |", "|---|---:|---:|---|---|"]
    for name, h, f, b, above in mapping:
        o.append(f"| {name.split()[0]} | {h} | {f} | {b} | {'yes' if above else 'no'} |")
    cnt = {b: sum(1 for r in mapping if r[3] == b) for b in ("low", "mid", "high")}
    o += ["", f"Count of the 12 listed frequencies by band: low {cnt['low']}, mid {cnt['mid']}, high {cnt['high']}. "
          f"Above the 184 Hz filter setting: {sum(1 for r in mapping if r[4])} of 12.", "",
          "The firmware keeps only the total energy of each third. Two lines in the same third cannot be told apart from the band energies, "
          "so the 22 model features cannot say which fault line (if any) is present.", "",
          "## 3. Can a 1.5 s window separate the lines?", "",
          f"Pairs of lines from different fault types closer than the Hann main lobe ({HANN_MAINLOBE_FULL_HZ:.2f} Hz):", "",
          "| Line A | Line B | Distance (Hz) |", "|---|---|---:|"]
    for a, b, d in sorted(close, key=lambda t: t[2]):
        o.append(f"| {a[0].split()[0]} harmonic {a[1]} ({a[2]} Hz) | {b[0].split()[0]} harmonic {b[1]} ({b[2]} Hz) | {d:.1f} |")
    if not close:
        o.append("| none | | |")
    o += ["", f"Shaft harmonics (k x {fr_rated:.2f} Hz, nameplate rated speed) within {HANN_MAINLOBE_FULL_HZ:.2f} Hz of a listed line (the line cannot be separated from that shaft harmonic in one window):", "",
          "| Line | Harmonic | Hz | Nearest shaft harmonic k | Distance (Hz) |", "|---|---:|---:|---:|---:|"]
    for name, h, f, k, d in sorted(shaft_close, key=lambda t: t[2]):
        o.append(f"| {name.split()[0]} | {h} | {f} | {k} | {d:.2f} |")
    o += ["", "Shaft harmonics here use the nameplate rated speed. The shaft speed varies a little with load (slip) and every line moves with it "
          "(section 0 gives the shift up to 1500 rpm). This part is a statement about what the window can resolve.", "",
          "## 4. What the exported data say about the three bands", "",
          "Share of total accelerometer band energy (sum of the three axes' sorted energies, i.e. the total_band_* columns) in each band. Median (10th to 90th percentile) over passed windows.", "",
          "| Group | Windows | Low (0 to 167 Hz) | Mid (167 to 333 Hz) | High (333 to 500 Hz) |", "|---|---:|---|---|---|"]
    for r in data_rows:
        o.append("| " + " | ".join(str(c) for c in r) + " |")
    o += ["", "Regimes use the limits of step 2b (largest axis std, training days only).", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(o) + "\n", encoding="utf-8")

    # ---- figure -------------------------------------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
                         "savefig.bbox": "tight", "axes.titlelocation": "left", "xtick.labelsize": 7, "ytick.labelsize": 7})
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3.0), gridspec_kw={"width_ratios": [1.5, 1]})
    cols = {"BPFO": "#4c72b0", "BPFI": "#d98e04", "BSF": "#2a9d8f", "FTF": "#8172b3"}
    for lo, hi, c in ((0, BAND_EDGES[0], "#f2f2f2"), (BAND_EDGES[0], BAND_EDGES[1], "#e3e3e3"), (BAND_EDGES[1], NYQUIST, "#f2f2f2")):
        a.axvspan(lo, hi, color=c, lw=0)
    for txt, xpos in (("low", BAND_EDGES[0] / 2), ("mid", sum(BAND_EDGES) / 2), ("high", (BAND_EDGES[1] + NYQUIST) / 2)):
        a.text(xpos, 4.35, txt, ha="center", fontsize=8, color="#555555")
    a.axvline(DLPF_HZ, color="#555555", ls="--", lw=0.9)
    a.text(DLPF_HZ + 4, 0.35, "184 Hz filter\nsetting", fontsize=7, color="#555555")
    for i, (name, vals) in enumerate(BEARING_TABLE.items()):
        key = name.split()[0]
        a.scatter(vals, [3 - i] * 3, color=cols[key], s=22, zorder=3)
        a.hlines(3 - i, 0, 500, color="#dddddd", lw=0.5, zorder=1)
    a.set_yticks([3, 2, 1, 0]); a.set_yticklabels([n.split()[0] for n in names])
    for k in range(1, 8):
        a.plot([k * fr_rated] * 2, [-0.75, -0.5], color="#999999", lw=0.8)
    a.text(200, -0.72, "ticks: multiples of the nameplate shaft speed", fontsize=7, color="#777777", va="center")
    a.set_xlim(0, NYQUIST); a.set_ylim(-1.1, 4.7)
    a.set_xlabel("Frequency (Hz)")
    a.set_title("Twelve fault lines against the firmware bands")
    a.text(-0.16, 1.06, "a", transform=a.transAxes, fontsize=10, fontweight="bold")
    labels = ["low", "mid", "high"]
    regs = [r for r in data_rows if r[0].startswith("regime")]
    med = np.array([[np.median(share[regime == int(r[0][-1])][:, j]) for j in range(3)] for r in regs])
    base = np.zeros(4)
    for j, (lab, c) in enumerate(zip(labels, ("#4c72b0", "#8fa8d0", "#d9d9d9"))):
        b.bar(range(4), med[:, j] * 100, bottom=base, color=c, label=lab, width=0.65)
        for i in range(4):
            if med[i, j] > 0.08:
                b.text(i, base[i] + med[i, j] * 50, f"{med[i, j] * 100:.0f}", ha="center", va="center", fontsize=7, color="white" if j == 0 else "black")
        base += med[:, j] * 100
    b.set_xticks(range(4)); b.set_xticklabels([f"R{i}" for i in range(4)])
    b.set_ylabel("Median share of band energy (%)")
    b.set_title("Where the energy is (medians)")
    b.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12), fontsize=7, frameon=False)
    b.text(-0.3, 1.06, "b", transform=b.transAxes, fontsize=10, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RESULTS / "fig_a1_frequency_coverage.png")
    print("\n".join(o))


if __name__ == "__main__":
    main()
