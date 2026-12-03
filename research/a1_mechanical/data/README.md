# Data

The data files are not committed (public repository, NWSDB field data).

## Source
- File: `a1_mech.csv.gz` (place it in this folder)
- InfluxDB bucket `pumps`, measurement `mech`
- Query range started 2026-09-01T00:00:00Z; exported 2026-11-28 (about 00:56 UTC)
- Readings span 2026-10-16 to 2026-11-27 (UTC)

## Integrity check (SHA-256)
`781a3eed7d0e7728597a0d0f378847d59290bfcd68953496cac5793a800f4d88`

`01_cleaning/01_prepare.py` checks this value before it reads the file.

## Created by the scripts
- `processed/a1_wide.csv.gz`: one row per message
- `processed/a1_flagged.csv.gz`: the same rows with quality flags
