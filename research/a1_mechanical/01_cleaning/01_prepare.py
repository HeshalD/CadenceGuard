"""Check the raw export and reshape it to one row per message.

The InfluxDB export has one row per (time, field). This script changes no values.
"""
import hashlib
import sys

import pandas as pd

from common import DATA, PROCESSED, WIDE_FILE, load_settings


def sha256_of(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    settings = load_settings()
    source = DATA / settings["input_file"]
    if not source.exists():
        sys.exit(f"Input not found: {source}")
    if sha256_of(source) != settings["input_sha256"]:
        sys.exit("SHA-256 does not match. This is not the recorded export.")
    print("SHA-256 check passed")

    long = pd.read_csv(
        source,
        comment="#",
        usecols=["_time", "_value", "_field", "_measurement", "pump_id", "node"],
        dtype=str,
    )
    # The export can repeat its header line between tables.
    long = long[long["_field"] != "_field"]

    if set(long["_measurement"].unique()) != {"mech"}:
        sys.exit("Unexpected measurement in the file")
    if long["pump_id"].nunique() != 1 or long["node"].nunique() != 1:
        sys.exit("More than one pump or node: these scripts expect one")

    values = pd.to_numeric(long["_value"], errors="coerce")
    unreadable = int((values.isna() & long["_value"].notna()).sum())
    if unreadable:
        sys.exit(f"{unreadable} values are not numbers")
    long = long.assign(
        _value=values,
        time_utc=pd.to_datetime(long["_time"], format="ISO8601", utc=True),
    )

    duplicates = int(long.duplicated(["time_utc", "_field"]).sum())
    if duplicates:
        sys.exit(f"{duplicates} duplicate (time, field) rows found")

    wide = long.pivot(index="time_utc", columns="_field", values="_value").sort_index()
    wide.columns.name = None

    PROCESSED.mkdir(parents=True, exist_ok=True)
    wide.to_csv(WIDE_FILE)
    print(f"Input values : {len(long):,}")
    print(f"Messages     : {len(wide):,}")
    print(f"Fields       : {wide.shape[1]}")
    print(f"Saved        : {WIDE_FILE}")


if __name__ == "__main__":
    main()
