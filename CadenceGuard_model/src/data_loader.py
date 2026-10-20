"""
Data loading utilities - the prototype's stand-in for "Component B's handoff".
"""

from __future__ import annotations

import pandas as pd

from . import config


def load_variant(variant: str) -> pd.DataFrame:
    if variant not in config.DATA_FILES:
        raise ValueError(f"Unknown variant '{variant}'. Choose from {list(config.DATA_FILES)}.")
    df = pd.read_csv(config.DATA_FILES[variant], parse_dates=["timestamp"])
    return df.sort_values(["pump_id", "timestamp"]).reset_index(drop=True)


def split_by_time(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split using the pre-computed `data_split` column (train/val/test),
    built per-pump, time-ordered - never randomly."""
    return {split: df[df["data_split"] == split].reset_index(drop=True)
            for split in ["train", "val", "test"]}


def list_pumps(df: pd.DataFrame) -> list[str]:
    return sorted(df["pump_id"].unique().tolist())
