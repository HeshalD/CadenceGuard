"""
Generates feature correlation heatmaps for all three CadenceGuard dataset variants:
  - Variant 1 (Mechanical Only: 69 features)
  - Variant 2 (Mechanical + Water Quality: 116 features)
  - Variant 3 (Fully Fused: 128 features)

Produces both:
  1. Comprehensive Full-Resolution Heatmaps (all features per variant)
  2. Key Discriminative Feature Heatmaps (with annotated correlation values)
  3. A 3-Panel Side-by-Side Comparative Figure
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from src import config, data_loader

OUT_DIR = PROJECT_ROOT / "outputs" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="white")


def generate_full_heatmap(df: pd.DataFrame, feature_cols: list[str], variant_name: str, title: str):
    """Generates and saves a full correlation heatmap for all features in the variant."""
    print(f"Generating full correlation heatmap for {variant_name} ({len(feature_cols)} features)...")
    corr = df[feature_cols].corr()

    # Mask upper triangle for clarity
    mask = np.triu(np.ones_like(corr, dtype=bool))

    # Dynamic figure size based on dimensionality
    fig_dim = max(14, int(len(feature_cols) * 0.22))
    fig, ax = plt.subplots(figsize=(fig_dim, fig_dim))

    cmap = sns.diverging_palette(230, 20, as_cmap=True)

    sns.heatmap(
        corr,
        mask=mask,
        cmap=cmap,
        vmax=1.0,
        vmin=-1.0,
        center=0.0,
        square=True,
        linewidths=0.2,
        cbar_kws={"shrink": 0.6, "label": "Pearson Correlation ($r$)"},
        xticklabels=True,
        yticklabels=True,
        ax=ax,
    )

    # Format ticks for readability
    ax.tick_params(axis="both", which="major", labelsize=6.5)
    plt.xticks(rotation=90)
    plt.yticks(rotation=0)
    ax.set_title(f"{title} — Full Feature Correlation Matrix ({len(feature_cols)} Features)", fontsize=14, fontweight="bold", pad=15)

    plt.tight_layout()
    out_path = OUT_DIR / f"{variant_name}_feature_heatmap_full.png"
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    print(f"  -> Saved: {out_path}")


def generate_key_annotated_heatmap(df: pd.DataFrame, key_cols: list[str], variant_name: str, title: str):
    """Generates an annotated heatmap for the top key representative features of the variant."""
    print(f"Generating annotated key-feature heatmap for {variant_name} ({len(key_cols)} features)...")
    corr = df[key_cols].corr()
    mask = np.triu(np.ones_like(corr, dtype=bool))

    fig, ax = plt.subplots(figsize=(12, 10))
    cmap = sns.diverging_palette(230, 20, as_cmap=True)

    sns.heatmap(
        corr,
        mask=mask,
        cmap=cmap,
        vmax=1.0,
        vmin=-1.0,
        center=0.0,
        annot=True,
        fmt=".2f",
        annot_kws={"size": 7.5},
        square=True,
        linewidths=0.5,
        cbar_kws={"shrink": 0.7, "label": "Pearson Correlation ($r$)"},
        ax=ax,
    )

    plt.xticks(rotation=45, ha="right", fontsize=9)
    plt.yticks(rotation=0, fontsize=9)
    ax.set_title(f"{title} — Key Diagnostic Features Correlation Matrix", fontsize=12, fontweight="bold", pad=12)

    plt.tight_layout()
    out_path = OUT_DIR / f"{variant_name}_feature_heatmap_key.png"
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    print(f"  -> Saved: {out_path}")


def main():
    # 1. Variant 1: Mechanical Only
    v1_df = data_loader.load_variant("variant1")
    v1_cols = config.FEATURE_COLS["variant1"]
    generate_full_heatmap(v1_df, v1_cols, "variant1", "Variant 1 (Mechanical Only)")

    # Key mechanical features
    v1_key = [
        "vibration", "vibration_roll_mean_6h", "vibration_roll_std_6h",
        "temperature", "temperature_roll_mean_6h", "current", "current_roll_mean_6h",
        "accel_x_rms", "accel_y_rms", "accel_z_rms",
        "accel_z_kurtosis", "accel_z_crest_factor", "accel_z_band_mid_energy",
        "ae_cps", "ae_band_mid", "mic_spectral_centroid_hz"
    ]
    generate_key_annotated_heatmap(v1_df, [c for c in v1_key if c in v1_df.columns], "variant1", "Variant 1")

    # 2. Variant 2: Mechanical + Water Quality
    v2_df = data_loader.load_variant("variant2")
    v2_cols = config.FEATURE_COLS["variant2"]
    generate_full_heatmap(v2_df, v2_cols, "variant2", "Variant 2 (Mechanical + Water Quality)")

    # Key mechanical + water quality features
    v2_key = [
        "vibration", "vibration_roll_mean_6h", "temperature", "current", "ae_cps",
        "pH", "pH_roll_mean_6h", "turbidity_ntu", "turbidity_roll_mean_6h",
        "conductivity", "conductivity_roll_mean_6h", "tds_ppm", "flow_lpm",
        "water_aggression_index", "ph_mv", "turbidity_mv"
    ]
    generate_key_annotated_heatmap(v2_df, [c for c in v2_key if c in v2_df.columns], "variant2", "Variant 2")

    # 3. Variant 3: Fully Fused
    v3_df = data_loader.load_variant("variant3")
    v3_cols = config.FEATURE_COLS["variant3"]
    generate_full_heatmap(v3_df, v3_cols, "variant3", "Variant 3 (Fully Fused)")

    # Key fully fused features (including weather and lags)
    v3_key = [
        "vibration", "vibration_roll_mean_6h", "temperature", "current", "ae_cps",
        "pH", "pH_roll_mean_6h", "pH_lag_1d",
        "turbidity_ntu", "turbidity_roll_mean_6h", "turbidity_lag_1d",
        "conductivity", "water_aggression_index", "pump_stress_index",
        "rainfall_mm", "rainfall_mm_lag_1d", "humidity_mean_pct"
    ]
    generate_key_annotated_heatmap(v3_df, [c for c in v3_key if c in v3_df.columns], "variant3", "Variant 3")

    # 4. Comparative 3-Panel Figure
    print("Generating 3-Panel Side-by-Side Comparative Figure...")
    fig, axes = plt.subplots(1, 3, figsize=(22, 6.5))

    panels = [
        (v1_df, [c for c in v1_key[:10] if c in v1_df.columns], "Variant 1 (Mechanical)", axes[0]),
        (v2_df, [c for c in v2_key[:10] if c in v2_df.columns], "Variant 2 (Mech + Water Quality)", axes[1]),
        (v3_df, [c for c in v3_key[:10] if c in v3_df.columns], "Variant 3 (Fully Fused + Lags)", axes[2]),
    ]

    cmap = sns.diverging_palette(230, 20, as_cmap=True)

    for df, cols, title, ax in panels:
        corr = df[cols].corr()
        mask = np.triu(np.ones_like(corr, dtype=bool))
        sns.heatmap(
            corr,
            mask=mask,
            cmap=cmap,
            vmax=1.0,
            vmin=-1.0,
            center=0.0,
            annot=True,
            fmt=".2f",
            annot_kws={"size": 6.8},
            square=True,
            linewidths=0.4,
            cbar=False,
            ax=ax,
        )
        ax.set_title(title, fontsize=11, fontweight="bold", pad=10)
        ax.tick_params(axis="both", labelsize=7.5)
        ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha="right")

    plt.suptitle("Cross-Variant Correlation Overview (Representative Telemetry)", fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    overview_path = OUT_DIR / "cross_variant_heatmaps_overview.png"
    fig.savefig(overview_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> Saved: {overview_path}")
    print("\nAll heatmaps successfully generated!")


if __name__ == "__main__":
    main()
