"""
live_cache.py  --  local cache of raw A1/A2 messages under data/live/cache/.

The 25 h lookback is read from InfluxDB ONCE (seed). After that each cycle reads only
from (newest cached timestamp - CACHE_OVERLAP_MIN) and merges by timestamp, so a poll
moves a few minutes of data, not 25 hours.

  refresh(cache, read_fn, now, seed_start)   read what is missing and merge it
  cache.window(start, stop)                  raw messages in [start, stop)
  cache.last_ts()                            newest cached message timestamp (or None)

All timestamps are tz-aware UTC.
"""

import json

import pandas as pd

import field_map as fm
import settings_live as cfg

OVERLAP = pd.Timedelta(minutes=cfg.CACHE_OVERLAP_MIN)


def _utc(ts):
    ts = pd.Timestamp(ts)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _normalize(df):
    """Make columns parquet-safe: flags -> nullable boolean, everything else -> float."""
    out = {}
    for col in df.columns:
        s = df[col]
        if fm._is_bool_like(s):
            out[col] = s.astype("boolean")
        elif s.dtype == object:
            out[col] = pd.to_numeric(s, errors="coerce")
        else:
            out[col] = s
    return pd.DataFrame(out, index=df.index)


class StreamCache:
    def __init__(self, measurement, site, pump_id, directory=None):
        self.dir = directory or cfg.CACHE_DIR
        stem = f"{measurement}__{site}__{pump_id}"
        self.path = self.dir / f"{stem}.parquet"
        self.meta_path = self.dir / f"{stem}.json"
        self.df = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC", name="time"))
        self.covered_from = None     # earliest time we have asked InfluxDB for
        self.read_through = None     # latest time we have asked InfluxDB for
        self._load()

    def _load(self):
        try:
            if self.path.exists():
                df = pd.read_parquet(self.path)
                df.index = pd.DatetimeIndex(pd.to_datetime(df.index, utc=True), name="time")
                self.df = df
            if self.meta_path.exists():
                meta = json.loads(self.meta_path.read_text())
                self.covered_from = _utc(meta["covered_from"]) if meta.get("covered_from") else None
                self.read_through = _utc(meta["read_through"]) if meta.get("read_through") else None
        except Exception as e:                    # a damaged cache is just a cache miss
            print(f"[warn] cache {self.path.name} unreadable ({type(e).__name__}); it will be rebuilt")
            self.df = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC", name="time"))
            self.covered_from = self.read_through = None

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        _normalize(self.df).to_parquet(self.path)
        self.meta_path.write_text(json.dumps({
            "covered_from": str(self.covered_from) if self.covered_from is not None else None,
            "read_through": str(self.read_through) if self.read_through is not None else None}))

    def last_ts(self):
        return None if self.df.empty else self.df.index.max()

    def merge(self, new):
        if new is None or new.empty:
            return 0
        new = _normalize(new)
        before = len(self.df)
        merged = new if self.df.empty else pd.concat([self.df, new])
        merged = merged.groupby(level=0).last().sort_index()      # newest read wins per timestamp
        merged.index.name = "time"
        self.df = merged
        return len(merged) - before

    def prune(self, before):
        self.df = self.df[self.df.index >= _utc(before)]
        if self.covered_from is not None and self.covered_from < _utc(before):
            self.covered_from = _utc(before)

    def window(self, start, stop):
        return self.df[(self.df.index >= _utc(start)) & (self.df.index < _utc(stop))]


def refresh(cache, read_fn, now, seed_start, reopen_from=None):
    """Bring the cache up to `now`. read_fn(start, stop) -> tidy DataFrame (UTC index).
    Each cycle re-reads from (newest cached timestamp - CACHE_OVERLAP_MIN), per measurement,
    so a message that arrives late inside that window is picked up. `reopen_from` (the
    pipeline cursor) additionally re-reads the not-yet-finalized region, so a late message
    anywhere after the cursor is picked up too. Data older than the cursor is not revisited.
    Returns the number of new rows merged."""
    now, seed_start = _utc(now), _utc(seed_start)
    stop = now + pd.Timedelta(minutes=1)
    added = 0

    if cache.covered_from is None or cache.read_through is None:
        added += cache.merge(read_fn(seed_start, stop))          # the one big seed read
        cache.covered_from, cache.read_through = seed_start, now
    else:
        if seed_start < cache.covered_from:                      # earlier history needed (--from moved back)
            added += cache.merge(read_fn(seed_start, cache.covered_from + OVERLAP))
            cache.covered_from = seed_start
        newest = cache.last_ts()
        base = cache.read_through if newest is None else newest   # empty cache: nothing newer to anchor on
        start = base - OVERLAP
        if reopen_from is not None:
            start = min(start, _utc(reopen_from))
        start = max(start, cache.covered_from)
        added += cache.merge(read_fn(start, stop))
        cache.read_through = now
    cache.save()
    return added
