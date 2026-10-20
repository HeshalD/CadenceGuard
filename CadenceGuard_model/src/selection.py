"""
Winner-selection logic shared by all three stages: pick the most accurate
model, but when several candidates are statistically indistinguishable on
accuracy, prefer the most efficient one - this is what "most accurate and
efficient" actually means in practice, rather than an arbitrary tie-break.
"""

from __future__ import annotations


def pick_winner(results: dict, primary_key: str, higher_is_better: bool,
                 tolerance: float) -> dict:
    """
    results: {model_name: {primary_key: value, "training_time_seconds": ..., ...}}
    tolerance: absolute margin within which two models are considered "tied"
               on accuracy (e.g. 0.01 for an AUC/F1 on a 0-1 scale, or a
               couple of days for RMSE).
    Returns {"winner": name, "tied_candidates": [...], "decided_by": "accuracy" | "efficiency"}.
    """
    valid = {k: v for k, v in results.items()
             if v[primary_key] == v[primary_key]}  # drop NaN (e.g. undefined AUC)
    if not valid:
        raise ValueError("No valid candidates to pick a winner from.")

    best_value = (max if higher_is_better else min)(v[primary_key] for v in valid.values())

    tied = [name for name, v in valid.items()
            if abs(v[primary_key] - best_value) <= tolerance]

    if len(tied) == 1:
        return {"winner": tied[0], "tied_candidates": tied, "decided_by": "accuracy"}

    # Multiple candidates are statistically tied on accuracy - break the tie
    # by efficiency: lowest training time first, inference latency as a
    # second tiebreaker in the (rare) event training time also ties.
    tied_sorted = sorted(
        tied,
        key=lambda name: (valid[name]["training_time_seconds"],
                           valid[name]["inference_latency_ms_per_window"]),
    )
    return {"winner": tied_sorted[0], "tied_candidates": tied, "decided_by": "efficiency"}
