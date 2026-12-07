# Phase C (offline slice): Condition A against Condition B

Status labels: **A** supported, **B** empirical, **C** not justified, **D** declared design choice.
Regimes and alarms describe sensor readings. They are NOT pump states or faults.

## 1. What Phase C asks and what can be done here

Phase C runs Condition A (raw transmission) and Condition B (the gated pipeline) in parallel and measures bandwidth, latency and detection performance against logged field events.

| Measure | Possible here? | What is done |
|---|---|---|
| Bandwidth | Arithmetic only (estimates, no wire capture) | C1 |
| Detection performance | No: no event log, no second condition run | C2 gives the event count a claim needs and the alarm rate now |
| Latency | No: no timing on the node | Protocol in section 5 |
| Field robustness | Yes, from message gaps | C3 |

## 2. Definitions (D)
- Condition A: raw transmission at a fixed rate. Two candidates are kept apart: A-continuous (every channel, full rate, 5.07 GB/day) and A-as-deployed (telemetry plus a raw capture every 5 min, about 24.5 MB/day). The proposal does not say which is meant. The 1000x target matches A-continuous against B-features (971 to 980x).
- Condition B: B-features (telemetry only, 5.18 to 5.23 MB/day) as the upper bound; B-gated (a message only when the Tier 0 gate opens) as the observed case.
- Alarm: step 2 forest score above 0.7332. Gate: total_std above 0.8919 g.

## 3. Results (results/summary.md)
- B-gated can never exceed B-features, so the reduction is at least 971x against A-continuous and at least 4.7x against A-as-deployed, whatever the alarm rate (A, arithmetic from step 4a sizes).
- Observed gate shares: train 1.01%, tune 0.29%, test 0.05%. Resulting bytes per day 52.2 kB, 15.1 kB, 2.5 kB (B, from the exported days; the shares differ by 20x between periods, so no single figure is representative).
- Events: with all logged events detected, 20 are needed for the 95% lower recall bound to reach 85.51%; 31 if one is missed, 42 if two (A, exact binomial). 85.51% is an accuracy figure from the literature; it is used only as a reference line.
- Forest alarms per full day: train 33.4, tune 29.4, test 7.1 (all unconfirmed).
- Gaps: 199 gaps above 35 s; 40.4% of the 25.14-day span has no message; 4 whole local days have none (11-14 to 11-17). Median day coverage 65.0%.

## 4. Matching rule (D, to fix before any field data is read)
- A logged event is **detected** if at least one alarm falls inside [event start - w, event end + w]. The window w is open: suggested to fix it once, in writing, before looking at alarms. Different w changes recall, so it is part of the result.
- An alarm that matches no logged event is **unconfirmed**, not false: an informal log misses events. Report unconfirmed alarms per day, not precision.
- An event during a gap in messages counts as **not observable**, listed separately, not as a miss.

## 5. Latency protocol (not run)
Stages: window end, feature computation, gate decision, MQTT publish, broker, Pi receipt, database write. Stages on the node need a node-side timer (micros) printed on serial; Pi and node clocks differ, so only same-clock differences are valid unless clock offset is measured. Report median and 95th percentile with n. Targets in the proposal (sub-10 to sub-20 ms) are not claimed here (C).

## 6. Event log
`event_log_template.csv`: one row per event, local time with its source, pump state before and after, node status. Needs a pump on/off log; without it no event is defined.

## 7. Thesis wording
"Without a field run, Condition A and Condition B were compared by message size arithmetic: Condition B sends at most one telemetry message per 30 s, a reduction of at least 971 times against continuous raw transmission and 4.7 times against the deployed raw capture schedule. Detection performance and latency were not measured."

## 8. Open problems
1. No event log, no pump log, no second condition run, no node timing.
2. Sizes are estimates, nothing measured on the wire.
3. Which of A-continuous or A-as-deployed is the proposal's Condition A.
4. Matching window w not fixed.
5. Gap analysis cannot separate lost messages from node reboots (no seq or up_s in the export); clock source unknown.
6. Alarm rates changed 1.16%, 1.02%, 0.25% across periods, which fits the unstable baseline found in Phase B.
