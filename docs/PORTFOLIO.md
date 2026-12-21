# Case study and reproducible measurements

A response team can face repeated submissions when a connection returns just after the server accepts a report. ResQ records the minimal request first, uses stable client IDs for retries and keeps evidence separate. A version conflict requires a new review. The operator owns dispatch and the research subsystem cannot act on a prediction.

Local SQLite reduces installation work and serializes writes. PostgreSQL with PostGIS adds spatial indexes, row policies and concurrent claims. A transactional SQL queue keeps state and notifications together. In exchange, database write contention limits throughput. A dedicated outbox dispatcher and partitioned area matching should be benchmarked before scaling.

## Two-region queue exercise

Run `.venv\Scripts\python.exe -m pytest tests/test_burst.py -q`. Inspect artifacts/burst.json. A disposable SQLite database holds 100 synthetic subscriptions, split equally between Pune and Mumbai. The test creates two drill bulletins. A worker processes three batches of ten and exits, then a second process drains seven batches. Wall time includes fan-out and Python startup. Delays are measured from burst start to each batch commit. This is an in-app queue measurement. No network provider, physical phone or user confirmation is involved.

| Measurement | Observed |
|---|---:|
| Wall time | 5.030 s |
| Throughput | 19.88 records/s |
| p50 | 4,688 ms |
| p95 and p99 | 4,779 ms |
| Combined worker CPU | 3.31 s |
| Highest worker peak working set | 87,117,824 bytes |
| Pending before restart / after recovery | 70 / 0 |
| Duplicate / wrong district | 0 / 0 |

In a separate run on database revision 008 the same two-district benchmark completed in 5.584 seconds at 17.91 records/s, with p50 5,229 ms and p95 and p99 5,313 ms. The two processes used 3.47 CPU seconds with a peak working set of 86,962,176 bytes. The 70 pending entries drained with zero duplicates and zero misroutes. The three-district targeting exercise below uses separate data.

A separate repeat with other local builds running took 9.263 s at 10.80 records/s. The second p50 was 8,830 ms and p95 and p99 were 8,973 ms. No duplicate or wrong-region delivery was observed in either run. Keep the workload and process-start overhead in mind when comparing these figures.

Local infrastructure charges for this run were zero. Device electricity, labor, external connectivity and future cloud services are excluded. Cold interpreter startup dominates a short run. This sample cannot establish production throughput.

## Three-district receipt check

Run `.venv\Scripts\python.exe scripts/travel_check.py` after setup. The script uses temporary local sign-ins, synthetic locations and the in-app delivery worker. Inspect `artifacts/delivery-evidence.json` for receipt revisions and matching reasons. The exercise polygon is fictional.

| Account | Before entry | After two position updates | After departure and correction |
|---|---|---|---|
| Nagpur resident with overlapping home and farm | 1 | 1 | 2, 1 |
| Mumbai visitor in Nagpur | None | 1 | 1 |
| Pune account outside the polygon | None | None | None |

Replaying either bulletin or repeating the position update created no duplicate receipt. The Pune account received HTTP 403 when trying to mark the visitor's receipt as opened. Only the visitor could open it in this exercise.

## High-flow lead times

The historical test compares predicted river discharge exceedances with a high-flow threshold. Surat supplied 730 eligible validation dates. Pune supplied 731 held-out dates per lead. The sharp loss of accuracy at longer leads limits the value of a seven-day score. These are retrospective comparisons against modeled flow. They cannot establish whether a home flooded or support issuing a warning.

| Lead | Pune F1 | False positives | Missed exceedances | Brier score |
|---|---:|---:|---:|---:|
| 1 day | 0.83495 | 9 | 8 | 0.023309 |
| 3 days | 0.60784 | 20 | 20 | 0.048992 |
| 7 days | 0.47619 | 29 | 26 | 0.063477 |

After preparing the [river data](../ml/outlook/README.md), run `python -m ml.outlook.run --cached-horizons`. Inspect per-site results and calibration bins in `artifacts/research/horizons.json`.

## Three-minute demonstration

- **0–45 seconds** — choose a district and language, inspect source times, try public contacts and enter the Water example. Explain why only 1,500 L fit.
- **45–105 seconds** — submit a synthetic report offline, reconnect, open the operator inbox in a separate pre-approved profile and review the receipt.
- **105–145 seconds** — assign an approved responder. Accept and resolve in another profile. Verify the citizen history.
- **145–180 seconds** — compare the saved research overlay against its reference and show the missing-data state. Finish with the official information links.

## Evidence-based résumé examples

- Implemented idempotent reporting and recovery, draining a 70-record backlog after replacing a worker in a 100-recipient simulation.
- Validated role and location controls with a disposable PostGIS deployment and a separate Auth and Firestore emulator suite.
- Compared five flood segmentation methods on a limited historical study, recording held-out F1 and documenting split and deployment limits in the [paper](../research/PAPER.md).
