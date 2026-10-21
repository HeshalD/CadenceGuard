#!/usr/bin/env python3
"""
Runs the full CadenceGuard / AquaGuard Component C comparative analysis:
Trains and evaluates all 9 candidate models (3 per stage) across all data variants:
- Variant 1: Mechanical Only (69 features)
- Variant 2: Mechanical + Water Quality (116 features)
- Variant 3: Fully Fused (128 features)

Total of 27 models evaluated, winners selected per stage per variant, cross-variant
ablation analyzed, and all artifacts written to outputs/ and frontend/data/.

Usage:
    python run_pipeline.py                  # Runs all 3 variants + cross-variant analysis
    python run_pipeline.py --variant variant1  # Runs only variant 1
"""

import argparse
import warnings

warnings.filterwarnings("ignore")

from src import config
from src.comparison import run_full_comparison, run_all_variants
from src.cross_variant_analysis import analyze_cross_variant_ablation, generate_cross_variant_figures
from src.export_frontend_data import export_all_frontend_data, export_frontend_data
from src.figures import generate_all_figures


def run_pipeline(variant_target: str = "all", verbose: bool = True):
    if variant_target == "all":
        print("=" * 80)
        print("CADENCEGUARD COMPONENT C: RUNNING PIPELINE FOR ALL 3 DATASET VARIANTS")
        print("=" * 80)
        
        all_results = run_all_variants(verbose=verbose)
        
        print("\n" + "=" * 80)
        print("GENERATING PER-VARIANT FIGURES...")
        print("=" * 80)
        for var, res in all_results.items():
            print(f"Generating figures for {var}...")
            generate_all_figures(res, variant=var)
            
        print("\n" + "=" * 80)
        print("PERFORMING CROSS-VARIANT ABLATION ANALYSIS...")
        print("=" * 80)
        ablation_payload = analyze_cross_variant_ablation(all_results)
        generate_cross_variant_figures(ablation_payload)
        
        print("\n" + "=" * 80)
        print("EXPORTING ALL FRONTEND DATA PAYLOADS...")
        print("=" * 80)
        export_all_frontend_data()
        
        print("\n" + "=" * 80)
        print("PIPELINE COMPLETED SUCCESSFULLY ACROSS ALL 3 VARIANTS!")
        print("Outputs written to:")
        print("  - outputs/variant1/ (models, results, figures)")
        print("  - outputs/variant2/ (models, results, figures)")
        print("  - outputs/variant3/ (models, results, figures)")
        print("  - outputs/cross_variant/ (synthesis results & comparative charts)")
        print("  - frontend/data/ (browser-ready payloads)")
        print("Next: launch the dashboard with  streamlit run frontend/app.py")
        print("=" * 80)
    else:
        print(f"\nRunning pipeline for {variant_target}...")
        results = run_full_comparison(variant=variant_target, verbose=verbose)
        print(f"\nGenerating figures for {variant_target}...")
        generate_all_figures(results, variant=variant_target)
        print(f"\nExporting frontend data for {variant_target}...")
        export_frontend_data(variant=variant_target)
        print(f"\nDone with {variant_target}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AquaGuard Component C Comparative Analysis Pipeline")
    parser.add_argument(
        "--variant",
        type=str,
        default="all",
        choices=["all", "variant1", "variant2", "variant3"],
        help="Target variant to train and evaluate (default: all)",
    )
    args = parser.parse_args()
    run_pipeline(variant_target=args.variant, verbose=True)
