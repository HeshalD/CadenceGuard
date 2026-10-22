
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "synthetic_sensor_data.csv"
PLOT_FILE = BASE_DIR / "data" / "rainfall_turbidity_diagnostic.png"

INTERVAL_MINUTES = 5


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    required = ["timestamp", "rainfall_mm", "turbidity_ntu"]
    missing = [c for c in required if c not in df.columns]

    if missing:
        raise ValueError(f"Missing columns: {missing}")

    for col in ["rainfall_mm", "turbidity_ntu"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=required).copy()

    # Plot the first two days to inspect individual rainfall events.
    start = df["timestamp"].min()
    end = start + pd.Timedelta(days=2)
    view = df[(df["timestamp"] >= start) & (df["timestamp"] < end)]

    fig, ax1 = plt.subplots(figsize=(13, 6))

    ax1.plot(
        view["timestamp"],
        view["turbidity_ntu"],
        label="Turbidity (NTU)",
    )
    ax1.set_xlabel("Timestamp")
    ax1.set_ylabel("Turbidity (NTU)")
    ax1.tick_params(axis="x", rotation=30)

    ax2 = ax1.twinx()
    ax2.bar(
        view["timestamp"],
        view["rainfall_mm"],
        width=0.003,
        alpha=0.35,
        label="Rainfall per interval",
    )
    ax2.set_ylabel("Rainfall (synthetic interval amount)")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    plt.title("Synthetic Rainfall and Turbidity")
    fig.tight_layout()
    fig.savefig(PLOT_FILE, dpi=150)
    plt.close(fig)

    print("Diagnostic plot saved:", PLOT_FILE)

    # Investigate how rainfall history relates to subsequent
    # turbidity change over several time windows.
    print("\nRainfall vs subsequent turbidity change")

    for rainfall_minutes in [5, 15, 30, 60]:
        rainfall_intervals = rainfall_minutes // INTERVAL_MINUTES

        rainfall_history = (
            df["rainfall_mm"]
            .shift(1)
            .rolling(
                rainfall_intervals,
                min_periods=rainfall_intervals,
            )
            .sum()
        )

        for horizon_minutes in [5, 15, 30, 60]:
            future_intervals = horizon_minutes // INTERVAL_MINUTES

            future_change = (
                df["turbidity_ntu"].shift(-future_intervals)
                - df["turbidity_ntu"]
            )

            paired = pd.DataFrame({
                "rainfall_history": rainfall_history,
                "future_turbidity_change": future_change,
            }).dropna()

            if (
                len(paired) >= 3
                and paired["rainfall_history"].nunique() > 1
                and paired["future_turbidity_change"].nunique() > 1
            ):
                corr = paired["rainfall_history"].corr(
                    paired["future_turbidity_change"]
                )
            else:
                corr = float("nan")

            print(
                f"Rainfall history={rainfall_minutes:2} min | "
                f"Future horizon={horizon_minutes:2} min | "
                f"Correlation={corr: .4f}"
            )


if __name__ == "__main__":
    main()
