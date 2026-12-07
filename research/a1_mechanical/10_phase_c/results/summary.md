# Phase C (offline slice): Condition A against Condition B, what can be shown without a field run

Regimes and alarms describe sensor readings. They are NOT pump states or faults (no pump log, no event log exists).

## Environment
- Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1
- Message sizes from step 4a (`04_bandwidth`): telemetry 1,798 to 1,814 B on the wire (mean per message), raw capture 66,969 B in 19 MQTT messages; 2,880 telemetry messages and 288 captures per full day

## C1. Bytes per day and per hour, Condition A against Condition B

The proposal defines Condition A as raw transmission at a fixed rate and Condition B as the gated pipeline that sends compact triggers and feature vectors. Step 4a measured candidates for each (all estimates, nothing measured on the wire):

| Name | What is sent | Bytes per day (lower to upper) | Per hour (mid) |
|---|---|---:|---:|
| A-continuous (S4) | every channel continuously at full rate | 5.07 GB | 211.41 MB |
| A-as-deployed (S1) | telemetry every 30 s plus a raw capture every 5 min | 24.47 MB to 24.51 MB | 1.02 MB |
| B-features (S2) | telemetry (feature vectors) every 30 s, no raw capture | 5.18 MB to 5.23 MB | 216.77 kB |
| B-gated (S3), Tier 0 gate, train messages | one telemetry message only when total_std is above 0.8919 g | 52.19 kB to 52.66 kB | 2.18 kB |
| B-gated (S3), Tier 0 gate, tune messages | one telemetry message only when total_std is above 0.8919 g | 15.11 kB to 15.24 kB | 632.20 B |
| B-gated (S3), Tier 0 gate, test messages | one telemetry message only when total_std is above 0.8919 g | 2.54 kB to 2.57 kB | 106.41 B |

Which of these is the proposal's Condition A or B is a declared choice (D): the proposal text does not say. The proposal's target of about 1000 times less bandwidth matches A-continuous against B-features (the ratio below), not A-as-deployed.

### Reduction factors (ratio of bytes per day; range over the lower and upper size estimates)

| A | B | Factor |
|---|---|---:|
| A-continuous | B-features | 971 to 980 |
| A-as-deployed | B-features | 4.7 to 4.7 |
| A-continuous | B-gated on train messages | 96,348 to 97,212 |
| A-as-deployed | B-gated on train messages | 465 to 470 |
| A-continuous | B-gated on tune messages | 332,923 to 335,908 |
| A-as-deployed | B-gated on tune messages | 1,605 to 1,623 |
| A-continuous | B-gated on test messages | 1,977,875 to 1,995,608 |
| A-as-deployed | B-gated on test messages | 9,537 to 9,641 |

### The bound that holds whatever the alarm rate

B-gated sends at most one telemetry message per 30 s, so its bytes per day can never exceed B-features (5.18 MB to 5.23 MB). The reduction factor against A-continuous is therefore at least 971 and against A-as-deployed at least 4.7, even if every window raised a trigger. If a trigger also released a raw capture, at most one capture per 5 min is possible, so the bytes per day could never exceed A-as-deployed.

### Bytes per hour as a function of the share of windows that trigger (B-gated, one telemetry message per trigger)

| Share of 30 s windows that trigger | Observed as | Bytes per hour (lower to upper) |
|---:|---|---:|
| 0.05% | Tier 0 gate on test messages | 105.94 B to 106.89 B |
| 0.25% | step 2 forest alarm on test messages | 529.70 B to 534.45 B |
| 0.29% | Tier 0 gate on tune messages | 629.38 B to 635.02 B |
| 1.01% | Tier 0 gate on train messages | 2.17 kB to 2.19 kB |
| 1.02% | step 2 forest alarm on tune messages | 2.20 kB to 2.22 kB |
| 1.16% | step 2 forest alarm on train messages | 2.51 kB to 2.53 kB |
| 100.00% | worst case: every window | 215.80 kB to 217.73 kB |

A sends the same bytes in a quiet hour and in an alarm hour (fixed rate). B-gated sends more in an alarm hour, up to the B-features figure. Shares are shares of messages that passed cleaning; the deployed node would see every window, and windows that failed the vibration checks (about 61% of main-period messages) are assumed to behave like passed ones (D, as step 4a).

## C2. Logged events: how many are needed, and what the detector raises now

Recall = logged events that had an alarm in the matching window divided by logged events. The matching window is a declared choice to fix before any data is read (D, open). With an informal log, an alarm that matches no logged event is **unconfirmed**, not false: an event may have gone unlogged. Precision is therefore not defined by an informal log; the count of unconfirmed alarms per day is.

Lower 95% bound of recall (one-sided, exact binomial) when all but `misses` of n logged events had an alarm:

| Logged events n | 0 missed | 1 missed | 2 missed |
|---:|---:|---:|---:|
| 5 | 54.9% | 34.3% | 18.9% |
| 10 | 74.1% | 60.6% | 49.3% |
| 15 | 81.9% | 72.1% | 63.7% |
| 20 | 86.1% | 78.4% | 71.7% |
| 25 | 88.7% | 82.4% | 76.9% |
| 30 | 90.5% | 85.1% | 80.5% |
| 40 | 92.8% | 88.7% | 85.1% |
| 60 | 95.1% | 92.3% | 89.9% |

Smallest number of logged events for which the lower bound reaches 85.51% (the proposal's literature figure; it is an accuracy figure, and accuracy is not defined without a labelled negative class, so it is used only as a reference line for recall): 20 events if none is missed, 31 if one is missed, 42 if two are missed.

Alarms the step 2 detector raised on the exported days (all-regime forest, threshold = 99th percentile of tune scores, nothing here is a confirmed event):

| Split | Messages scored | Alarms | Share (95% interval) | Alarms per full day of 2,880 messages (95% interval) |
|---|---:|---:|---|---|
| train | 7,839 | 91 | 1.16% (0.94% to 1.42%) | 33.4 (26.9 to 41.0) |
| tune | 2,743 | 28 | 1.02% (0.68% to 1.47%) | 29.4 (19.6 to 42.4) |
| test | 6,111 | 15 | 0.25% (0.14% to 0.40%) | 7.1 (4.0 to 11.7) |

The train row is in-sample. The threshold is set on the tune days, so the tune row is 1% by design.

## C3. Field robustness: gaps between consecutive messages

Messages in the main period: 42,897, from 2026-11-02 03:24 to 2026-11-27 06:41 (UTC+05:30), span 25.14 days. Normal gap: median 30.19 s, 99th percentile 30.23 s.

| Gap between consecutive messages | Count | Time in these gaps | Share of the span |
|---|---:|---:|---:|
| up to 35 s (normal) | 42,697 | 358.06 h | 59.4% |
| 35 s to 65 s (about one message missing) | 94 | 1.38 h | 0.2% |
| 65 s to 5 min | 69 | 2.54 h | 0.4% |
| 5 min to 1 h | 23 | 6.04 h | 1.0% |
| over 1 h | 13 | 235.25 h | 39.0% |

Gaps above 35 s: 199; time without a message (gap minus one normal interval): 243.55 h, 40.4% of the span.

Five longest gaps (local time):

| Start | End | Length |
|---|---|---:|
| 2026-11-13 14:02 | 2026-11-18 16:04 | 122.03 h |
| 2026-11-23 05:18 | 2026-11-24 09:08 | 27.83 h |
| 2026-11-04 16:32 | 2026-11-05 17:34 | 25.03 h |
| 2026-11-22 02:03 | 2026-11-22 17:43 | 15.67 h |
| 2026-11-02 04:40 | 2026-11-02 18:51 | 14.17 h |

Messages per local day as a share of a full day (2,880), over all 26 local days of the span including days with no message: median 65.0%, 4 days with no message (11-14, 11-15, 11-16, 11-17), 10 days below 50%, highest 99.4%. The timestamps are the times stored in InfluxDB; whether they are the node's or the Pi's clock is not known here.

The export has no `seq` or `up_s` counters, so lost messages cannot be told apart from node reboots, and the time between publishing and storing cannot be measured.

