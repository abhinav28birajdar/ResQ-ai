# Presentation outline and supervised demonstration

## Eight-slide outline

| Slide | Talking point | Evidence to show |
| --- | --- | --- |
| 1. Reporting during disruption | A request must survive loss of connectivity. Human acknowledgment is a separate event. | Citizen reporting states in [the user guide](../docs/USER-GUIDE.md). |
| 2. Evidence boundaries | Private reports stay in the exercise workspace. Research uses historical scenes only. | [Architecture](../docs/ARCHITECTURE.md) and the local research allowlist. |
| 3. A measurable question | Can availability-aware fusion improve accuracy and calibration on a new region? | Seven training events, two validation events, a later Ukerewe holdout. |
| 4. Inputs and exclusions | Compare common clear water labels. Keep clouds, permanent water and absent reference coverage separate. | Satellite and Reference layers, [data card](CARDS.md). |
| 5. Models and protocol | Explain the CPU budget, validation thresholds, spectral index, segmentation networks, terrain and seven days of precipitation. | Model comparison and dataset tables. |
| 6. Negative result | The transformer reached F1 of .691. Masked fusion missed 10,590 reference positives. | [Study chart](comparison.svg), Errors layer and reliability table. |
| 7. Human decision points | Show skipped or ambiguous pixels, missing-source abstention and a reviewed reservation. A geometric intersection alone cannot establish road access. | Stress tests, infrastructure overlap and relief stock movements. |
| 8. Limits and next experiment | Independent Indian geographic holdouts, dated radar, broader calibration sets, reviewed damage and severity targets. | [Paper limitations](PAPER.md) and [current verification ledger](../docs/STATUS.md). |

## Ten-minute demonstration

Start the loopback web stack using the [project guide](../README.md). Use only an isolated exercise database and browser profile. Have the trained local run available before the session. Keep real emergency communications and sensors unused.

1. **Open the historical study.** Under More, choose Flood research. Confirm the run is labeled historical, then select Satellite, Reference and Prediction. Point to the timestamp and excluded area. Switch to Errors and Uncertainty. Inspect the masked method's threshold, confusion counts, stress tests and the zero coverage when optical evidence is missing. Download the manifest and confirm the test scene and metric values. The comparison remains valid even though the masked model performed poorly. Scroll to Infrastructure change, High river flow and Reported human impact. Explain why image changes, simulated discharge and historical fatality counts are different outcomes.
2. **Disconnect the test browser.** While still online, visit the dashboard and wait for the production shell to be cached. In the isolated browser's network controls, enable offline mode. Choose Send SOS and write a clearly invented drill message about two people near a practice site needing water. Skip GPS and attachments. Submit, reload, and show the queued state. Restore connectivity and check My reports for a single received request.
3. **Review at the desk.** In Command centre open the request, read the original, assign a reviewed priority with a reason and acknowledge it. If a second drill report is present, use Keep or Link with an explicit comparison. Select an active field team and assign the incident.
4. **Accept in the field.** Select Field response and the assigned team, accept and add a field note. Request supplies. Review access and approve the exercise request at the desk. Use a verified practice route only within the drill.
5. **Commit and reconcile.** Under Relief partners confirm stock for the chosen partner. Add a drill pledge if needed. Compare plans, confirm a bounded reservation with a reason and show the committed quantity before recording delivery. Verify the stock movements and resolve the incident. Return to My reports to inspect status history.
6. **Demonstrate source limits.** Choose हिन्दी or मराठी from the language menu. Open Safety guide, select a supported flood topic and inspect its citation. Ask an unsupported question and show the fallback. Return to the historical study to explain why neither the guide nor the experimental model can dispatch aid.

For a shorter academic defense, use slides 3–6 with the saved manifest and three GeoTIFFs. If sources are offline, present the dates and coverage exactly as recorded. A missing run or missing model is a failure state, never a reason to display a previous number as current.
