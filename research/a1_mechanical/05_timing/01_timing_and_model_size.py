"""Step 4b: how big is the Isolation Forest, how many operations does one window need,
and how long does scoring take on THIS computer?

What this step can and cannot show (read this first):
  * Timings are for THIS computer running Python. They are NOT ESP32 timings and must
    not be quoted as device latency. The ESP32's own feature-pass time is printed by the
    firmware (`[FEAT] pass done in N ms`) and is not in the export.
  * Two quantities do not depend on the computer and carry the argument for the device:
    the size of the model and the number of comparisons needed per window.
  * The forests are the same as in step 2 (scikit-learn defaults, seeds 0 to 4, trained on
    the training split of the cleaning v2 model table, 22 features).
  * Compact model layout (declared design choice, status D): one 8-byte record per tree
    node (feature index, float32 threshold or leaf value, right-child index; the left child
    is the next record). It is a size estimate for a layout we chose, not a measured size
    of any firmware.
  * Equivalence check: the compact model is rebuilt from the trained trees and its scores
    are compared with scikit-learn's, first in float64 and then with float32 thresholds.
    This shows the arrays hold the model. It does not show the model runs on the ESP32.

Isolation Forest score (Liu, Ting and Zhou 2008), as scikit-learn computes it:
  per tree, h(x) = depth of the leaf reached + c(training samples in that leaf)
  c(n) = 0 for n <= 1, 1 for n = 2, else 2 (ln(n - 1) + 0.5772156649) - 2 (n - 1) / n
  score = 2 ** ( - mean_over_trees(h) / c(max_samples) ), higher = more unusual.
"""
import json
import math
import platform
import time

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest

from paths import MODEL_TABLE, RESULTS

SEEDS = (0, 1, 2, 3, 4)
THRESHOLD_PERCENTILE = 99.0          # as step 2
GATE_PERCENTILE = 99.0               # as step 3
TIMED_WINDOWS = 500                  # windows timed one at a time
NODE_BYTES = 8                       # declared compact layout, see above
EULER_GAMMA = 0.5772156649


def read_time_table(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, keep_default_na=False, na_values=[""])
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    return df


def avg_path_length(n: np.ndarray) -> np.ndarray:
    n = np.asarray(n, dtype=float)
    out = np.zeros_like(n)
    out[n == 2] = 1.0
    big = n > 2
    out[big] = 2.0 * (np.log(n[big] - 1.0) + EULER_GAMMA) - 2.0 * (n[big] - 1.0) / n[big]
    return out


def node_depths(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Number of edges from the root to every node (root = 0). Computed here, not taken from
    scikit-learn, so that the convention is explicit."""
    depth = np.zeros(len(left), dtype=np.int64)
    stack = [0]
    while stack:
        i = stack.pop()
        for child in (left[i], right[i]):
            if child != -1:
                depth[child] = depth[i] + 1
                stack.append(child)
    return depth


def export_forest(forest: IsolationForest) -> dict:
    """Compact arrays per tree: global feature index (-1 at a leaf), threshold,
    left, right, leaf value h = depth + c(leaf size), and the depth of every node."""
    trees = []
    for est, cols in zip(forest.estimators_, forest.estimators_features_):
        t = est.tree_
        leaf = t.children_left == -1
        feature = np.where(leaf, -1, np.asarray(cols)[np.maximum(t.feature, 0)])
        depth = node_depths(t.children_left, t.children_right)     # root = 0 (edges from the root)
        h = depth + avg_path_length(t.n_node_samples)
        trees.append({"feature": feature.astype(np.int64), "threshold": t.threshold.copy(),
                      "left": t.children_left.copy(), "right": t.children_right.copy(),
                      "leaf_h": h, "depth": depth.astype(np.int64), "leaf": leaf})
    return {"trees": trees, "c_max": float(avg_path_length([forest.max_samples_])[0])}


def score_export(model: dict, x: np.ndarray, float32_thresholds: bool = False):
    """Vectorised scorer on the exported arrays. Returns (score, comparisons per window)."""
    x32 = x.astype(np.float32)                       # scikit-learn compares float32 inputs
    n = x32.shape[0]
    total_h = np.zeros(n)
    comparisons = np.zeros(n, dtype=np.int64)
    rows = np.arange(n)
    for t in model["trees"]:
        thr = t["threshold"].astype(np.float32) if float32_thresholds else t["threshold"]
        node = np.zeros(n, dtype=np.int64)
        active = ~t["leaf"][node]
        while active.any():
            idx = np.where(active)[0]
            nd = node[idx]
            go_left = x32[idx, t["feature"][nd]] <= thr[nd]
            node[idx] = np.where(go_left, t["left"][nd], t["right"][nd])
            comparisons[idx] += 1
            active = ~t["leaf"][node]
        total_h += t["leaf_h"][node]
    score = 2.0 ** (-(total_h / len(model["trees"])) / model["c_max"])
    return score, comparisons


def to_python_lists(model: dict) -> list:
    return [{k: v.tolist() for k, v in t.items()} for t in model["trees"]]


def walk_one(py_trees: list, c_max: float, row: list) -> float:
    """Pure Python scoring of one window, using only the exported arrays."""
    total = 0.0
    for t in py_trees:
        feat, thr, left, right, leaf, h = t["feature"], t["threshold"], t["left"], t["right"], t["leaf"], t["leaf_h"]
        node = 0
        while not leaf[node]:
            node = left[node] if row[feat[node]] <= thr[node] else right[node]
        total += h[node]
    return 2.0 ** (-(total / len(py_trees)) / c_max)


def stats_ns(values: list) -> dict:
    a = np.asarray(values, dtype=float)
    return {"median": float(np.median(a)), "p95": float(np.percentile(a, 95)),
            "p99": float(np.percentile(a, 99)), "max": float(a.max())}


def fmt_time(ns: float) -> str:
    if ns >= 1e6:
        return f"{ns / 1e6:,.2f} ms"
    if ns >= 1e3:
        return f"{ns / 1e3:,.1f} us"
    return f"{ns:,.0f} ns"


def time_calls(func, args_list) -> dict:
    func(*args_list[0])                                  # warm-up, not timed
    times = []
    for args in args_list:
        t0 = time.perf_counter_ns()
        func(*args)
        times.append(time.perf_counter_ns() - t0)
    return stats_ns(times)


def main() -> None:
    table = read_time_table(MODEL_TABLE)
    split = table["split"].astype(str).to_numpy()
    features = [c for c in table.columns if c != "split"]
    x = table[features].to_numpy()
    x_train, x_tune, x_test = (x[split == s] for s in ("train", "tune", "test"))

    forests = [IsolationForest(random_state=s).fit(x_train) for s in SEEDS]
    models = [export_forest(f) for f in forests]

    # ---- model size -----------------------------------------------------------------------
    rows = []
    for seed, f, m in zip(SEEDS, forests, models):
        nodes = sum(len(t["feature"]) for t in m["trees"])
        leaves = sum(int(t["leaf"].sum()) for t in m["trees"])
        max_depth = max(int(t["depth"].max()) for t in m["trees"])
        rows.append((seed, len(m["trees"]), nodes, leaves, max_depth, nodes * NODE_BYTES))

    # ---- equivalence of the compact model with scikit-learn ---------------------------------
    sk_score = np.mean([-f.score_samples(x) for f in forests], axis=0)
    ex_score = np.mean([score_export(m, x)[0] for m in models], axis=0)
    f32_score = np.mean([score_export(m, x, True)[0] for m in models], axis=0)
    thr_alarm = np.percentile(sk_score[split == "tune"], THRESHOLD_PERCENTILE)
    diff64 = np.abs(sk_score - ex_score).max()
    diff32 = np.abs(sk_score - f32_score).max()
    changed32 = int(((sk_score > thr_alarm) != (f32_score > thr_alarm)).sum())

    # ---- comparisons needed per window --------------------------------------------------------
    comps_forest = np.stack([score_export(m, x_test)[1] for m in models])        # (5, n_test)
    one = comps_forest[0]
    five = comps_forest.sum(axis=0)

    # ---- timing on this computer ------------------------------------------------------------------
    rng_rows = x_test[:TIMED_WINDOWS]
    total_std_idx = features.index("total_std")
    s_min, s_mid, s_max = (features.index(c) for c in ("std_min", "std_mid", "std_max"))
    gate_thr = float(np.percentile(x_train[:, total_std_idx], GATE_PERCENTILE))
    gate_args = [(float(r[s_min]), float(r[s_mid]), float(r[s_max])) for r in rng_rows]
    t_gate = time_calls(lambda a, b, c: math.sqrt(a * a + b * b + c * c) > gate_thr, gate_args)

    one_row = [(r.reshape(1, -1),) for r in rng_rows]
    t_sk1 = time_calls(lambda r: -forests[0].score_samples(r), one_row)
    t_sk5 = time_calls(lambda r: np.mean([-f.score_samples(r) for f in forests], axis=0), one_row)

    py1 = to_python_lists(models[0])
    py5 = [to_python_lists(m) for m in models]
    list_rows = [(r.astype(np.float32).tolist(),) for r in rng_rows]
    t_py1 = time_calls(lambda r: walk_one(py1, models[0]["c_max"], r), list_rows)
    t_py5 = time_calls(lambda r: [walk_one(p, m["c_max"], r) for p, m in zip(py5, models)], list_rows)

    t0 = time.perf_counter_ns()
    _ = [score_export(m, x_test)[0] for m in models]
    batch_ns = (time.perf_counter_ns() - t0) / len(x_test)

    # one pure-Python result must equal the vectorised export (sanity)
    py_check = max(abs(walk_one(py1, models[0]["c_max"], list_rows[i][0])
                       - score_export(models[0], rng_rows[i:i + 1])[0][0]) for i in range(20))

    out = ["# Step 4b: model size, operations per window and timing on this computer", "",
           "Timings are for this computer running Python. They are NOT ESP32 timings.", "",
           "## Environment",
           f"- Platform: {platform.platform()}", f"- Processor: {platform.processor() or 'not reported'}",
           f"- Python {platform.python_version()}, numpy {np.__version__}, scikit-learn {sklearn.__version__}",
           f"- Training windows: {len(x_train):,}; features: {len(features)}; seeds: {list(SEEDS)}", "",
           "## Size of the forests (compact layout: 8 bytes per tree node)", "",
           "| Seed | Trees | Nodes | Leaves | Deepest leaf | Size |", "|---:|---:|---:|---:|---:|---:|"]
    for seed, trees, nodes, leaves, depth, size in rows:
        out.append(f"| {seed} | {trees} | {nodes:,} | {leaves:,} | {depth} | {size / 1e3:,.1f} kB |")
    five_bytes = sum(r[5] for r in rows)
    out += ["", f"- One forest: about {rows[0][5] / 1e3:,.1f} kB. Five forests: about {five_bytes / 1e3:,.1f} kB.",
            f"- max_samples used by scikit-learn per tree: {forests[0].max_samples_}", "",
            "## Does the compact model reproduce scikit-learn?",
            f"- Largest score difference, float64 arrays: {diff64:.2e}",
            f"- Largest score difference, float32 thresholds: {diff32:.2e}",
            f"- Windows (of {len(x):,}) whose alarm decision changes with float32 thresholds: {changed32}",
            f"- Pure Python walk against the vectorised export (20 windows): {py_check:.2e}", "",
            "## Comparisons needed to score one test window",
            "A comparison is one 'is feature <= threshold' test at a tree node.", "",
            "| Model | Median | 99th percentile | Maximum |", "|---|---:|---:|---:|",
            f"| One forest (100 trees) | {np.median(one):.0f} | {np.percentile(one, 99):.0f} | {one.max()} |",
            f"| Five forests (500 trees) | {np.median(five):.0f} | {np.percentile(five, 99):.0f} | {five.max()} |", "",
            f"## Timing on this computer ({TIMED_WINDOWS} test windows, one at a time)", "",
            "| Step | Median | 95th percentile | 99th percentile | Maximum |", "|---|---:|---:|---:|---:|"]
    for name, s in (("Tier 0 gate on total_std (Python)", t_gate),
                    ("Score, one forest, scikit-learn call", t_sk1),
                    ("Score, five forests, scikit-learn calls", t_sk5),
                    ("Score, one forest, pure Python walk of the exported arrays", t_py1),
                    ("Score, five forests, pure Python walk of the exported arrays", t_py5)):
        out.append(f"| {name} | {fmt_time(s['median'])} | {fmt_time(s['p95'])} | {fmt_time(s['p99'])} | {fmt_time(s['max'])} |")
    out += ["", f"- Five forests scored as one batch of {len(x_test):,} windows with numpy: "
                f"{fmt_time(batch_ns)} per window (average).", "",
            "## Settings", "```json",
            json.dumps({"seeds": list(SEEDS), "timed_windows": TIMED_WINDOWS, "node_bytes": NODE_BYTES,
                        "gate_percentile": GATE_PERCENTILE, "gate_threshold_g": gate_thr,
                        "isolation_forest": "scikit-learn defaults", "features": features}, indent=2),
            "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
