import numpy as np
import pandas as pd

import live_cache as lc

NOW = pd.Timestamp("2026-01-02T12:00:00Z")


def rows(start, n, step="30s", **cols):
    idx = pd.date_range(start, periods=n, freq=step, tz="UTC")
    return pd.DataFrame({k: v for k, v in cols.items()}, index=idx)


class Source:
    """Records every read the cache asks for."""
    def __init__(self, df):
        self.df, self.calls = df, []

    def __call__(self, start, stop):
        self.calls.append((start, stop))
        return self.df[(self.df.index >= start) & (self.df.index < stop)]


def make_cache(tmp_path):
    return lc.StreamCache("mech", "badulla", "test", directory=tmp_path)


def test_seed_reads_the_full_lookback_once_then_only_the_tail(tmp_path):
    src = Source(rows("2026-01-01T11:00:00Z", 2900, temp_c=40.0))     # ~24 h of 30 s messages
    cache = make_cache(tmp_path)
    seed = NOW - pd.Timedelta(hours=25)
    lc.refresh(cache, src, NOW, seed)
    assert src.calls[0][0] == seed

    later = NOW + pd.Timedelta(minutes=1)
    lc.refresh(cache, src, later, seed)
    start, stop = src.calls[1]
    assert start == src.df.index.max() - lc.OVERLAP                    # newest cached timestamp - 5 min
    assert start > seed and stop - start < pd.Timedelta(hours=2)       # incremental, not the 25 h seed
    assert len(src.calls) == 2


def test_merge_deduplicates_by_timestamp(tmp_path):
    cache = make_cache(tmp_path)
    cache.merge(rows("2026-01-02T10:00:00Z", 4, temp_c=[1.0, 2.0, 3.0, 4.0]))
    cache.merge(rows("2026-01-02T10:01:00Z", 4, temp_c=[30.0, 40.0, 50.0, 60.0]))   # overlaps 2 rows
    assert len(cache.df) == 6 and cache.df.index.is_unique and cache.df.index.is_monotonic_increasing
    assert cache.df["temp_c"].tolist() == [1.0, 2.0, 30.0, 40.0, 50.0, 60.0]       # newest read wins


def test_empty_stream_is_not_reread_in_full_every_cycle(tmp_path):
    src = Source(rows("2026-01-01T00:00:00Z", 0, temp_c=[]))
    cache = make_cache(tmp_path)
    seed = NOW - pd.Timedelta(hours=25)
    lc.refresh(cache, src, NOW, seed)
    lc.refresh(cache, src, NOW + pd.Timedelta(minutes=1), seed)
    assert src.calls[1][0] > seed and src.calls[1][1] - src.calls[1][0] < pd.Timedelta(minutes=10)


def test_cache_survives_restart_with_bool_and_nan_columns(tmp_path):
    cache = make_cache(tmp_path)
    df = rows("2026-01-02T10:00:00Z", 3, ph_valid=[True, False, None], temp_c=[1.0, np.nan, 3.0])
    src = Source(df)
    lc.refresh(cache, src, NOW, NOW - pd.Timedelta(hours=25))
    again = make_cache(tmp_path)
    assert len(again.df) == 3 and str(again.df.index.tz) == "UTC"
    assert again.covered_from is not None and again.read_through == NOW
    src2 = Source(df)
    lc.refresh(again, src2, NOW + pd.Timedelta(minutes=1), NOW - pd.Timedelta(hours=25))
    assert len(src2.calls) == 1 and src2.calls[0][0] == df.index.max() - lc.OVERLAP   # no second seed


def test_reading_earlier_history_only_fetches_the_missing_part(tmp_path):
    src = Source(rows("2026-01-01T00:00:00Z", 6000, temp_c=1.0))
    cache = make_cache(tmp_path)
    lc.refresh(cache, src, NOW, NOW - pd.Timedelta(hours=10))
    lc.refresh(cache, src, NOW, NOW - pd.Timedelta(hours=30))
    start, stop = src.calls[1]
    assert start == NOW - pd.Timedelta(hours=30) and stop <= NOW - pd.Timedelta(hours=10) + lc.OVERLAP


def test_window_and_prune(tmp_path):
    cache = make_cache(tmp_path)
    cache.merge(rows("2026-01-02T10:00:00Z", 10, temp_c=1.0))
    assert len(cache.window("2026-01-02T10:01:00Z", "2026-01-02T10:03:00Z")) == 4
    cache.prune("2026-01-02T10:03:00Z")
    assert cache.df.index.min() == pd.Timestamp("2026-01-02T10:03:00Z")


def test_late_message_inside_the_overlap_is_picked_up(tmp_path):
    full = rows("2026-01-02T10:00:00Z", 40, temp_c=1.0)                   # 10:00:00 .. 10:19:30
    late = pd.Timestamp("2026-01-02T10:17:00Z")
    src = Source(full.drop(index=late))                                  # the 10:17:00 message is not there yet
    cache = make_cache(tmp_path)
    now1 = pd.Timestamp("2026-01-02T10:20:00Z")
    lc.refresh(cache, src, now1, now1 - pd.Timedelta(hours=25))
    assert late not in cache.df.index

    src.df = full                                                        # it arrives after the poll
    lc.refresh(cache, src, now1 + pd.Timedelta(minutes=1), now1 - pd.Timedelta(hours=25))
    assert late in cache.df.index and len(cache.df) == 40


def test_late_message_in_an_earlier_gap_needs_reopen_from_the_cursor(tmp_path):
    first = rows("2026-01-02T10:00:00Z", 11, temp_c=1.0)                 # 10:00:00 .. 10:05:00
    second = rows("2026-01-02T10:12:00Z", 16, temp_c=1.0)                # 10:12:00 .. 10:19:30  (gap 10:05-10:12)
    late = pd.Timestamp("2026-01-02T10:08:00Z")                          # older than newest - 5 min (10:14:30)
    full = pd.concat([first, second, rows("2026-01-02T10:08:00Z", 1, temp_c=1.0)]).sort_index()
    seed = pd.Timestamp("2026-01-01T10:00:00Z")
    now1 = pd.Timestamp("2026-01-02T10:20:00Z")

    def run(reopen_from):
        d = tmp_path / ("a" if reopen_from is None else "b")
        d.mkdir()
        cache = lc.StreamCache("mech", "badulla", "test", directory=d)
        src = Source(pd.concat([first, second]))
        lc.refresh(cache, src, now1, seed, reopen_from=reopen_from)
        src.df = full                                                    # late arrival after the poll
        lc.refresh(cache, src, now1 + pd.Timedelta(minutes=1), seed, reopen_from=reopen_from)
        return late in cache.df.index

    assert run(reopen_from=pd.Timestamp("2026-01-02T10:00:00Z")) is True   # pipeline cursor still before the gap
    assert run(reopen_from=None) is False       # the plain newest-5min rule alone cannot see that far back


def test_corrupt_cache_is_rebuilt_not_fatal(tmp_path):
    (tmp_path / "mech__badulla__test.parquet").write_bytes(b"garbage")
    assert make_cache(tmp_path).df.empty
