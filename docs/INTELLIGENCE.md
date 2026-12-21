# Local intelligence and evaluation

These features support human review. There is no automatic dispatch, operational priority, incident merge, public alert or stock movement. See [public source and safety notes](SAFETY.md) for feed provenance and scope.

## Components and interfaces

|Component|Execution and output|
|---|---|
|`services/intelligence/router.py` and `feeds.py`|The public FastAPI router mounted under `/api/v1` provides GET `/live?region=Pune&language=en`, `/guidance?language=en&q=flood`, `/contacts?region=Pune&language=en` and `/facilities?region=Pune`. Accepted regions are Pune, Mumbai and Nagpur. Languages are en, hi and mr. See `apps/web/app/feed-types.ts` for field names.|
|`guidance.py`|Look up a supported hazard using audited topic aliases. Sparse, unit-normalized character-trigram embeddings rank candidate cards. The active library has one approved source excerpt per topic per language. Multiple competing versions cause abstention. The reader receives a cited, locally paraphrased card. No free-form generative model is used.|
|`analysis.py`|The worker extracts exact character offsets and text for location, time, counts, urgency and supply mentions. The recognizer is a rule-based lexicon, version span-trigram-1. Counts, negation and peer disagreements require human checking. Unicode offsets refer to Python code points. Photo quality checks use dimensions, brightness and edge contrast. A flag never establishes damage or authenticity.|
|`analysis.py` and `services/worker/engine.py`|Compare up to 100 same-region reports. Reject peers over six hours apart or over 1,500 m apart when both positions exist. Compare normalized trigram embeddings with shared urgency and need concepts. At least 0.25 cosine similarity is required, increasing to 0.8 when coordinates and matching manual location are missing. Up to five suggestions go to the reviewer. Similarity is not probability. These are unvalidated heuristic thresholds.|
|`planning.py`|Compare a greedy oldest-request, fastest-compatible-stock policy with integral maximum flow over supply and demand nodes. Progressive 20% request-coverage bands preserve earlier fulfilled amounts. Reverse edges allow reassignment among suppliers. Check organization, approval, verified access, compatibility, time, remaining demand, trip capacity and availability before any proposal. The API repeats checks within reservation transactions.|
|`transcribe.py` and `voice_model.py`|An optional subprocess receives a bounded audio note over stdin, decodes in memory, uses 16 kHz mono input and a local tiny multilingual model on two CPU threads. No microphone or network access is needed for inference. The first minute and at most 2,400 characters are retained in the analysis result. The original evidence remains available under the normal media retention policy.|

## Reproduction

Run these commands from the project root after installing the main API environment. The last two commands in the first block produce machine-readable evidence.

```powershell
.venv\Scripts\python.exe -m pytest tests/test_intelligence.py -q
.venv\Scripts\ruff.exe check services/intelligence tests/test_intelligence.py
.venv\Scripts\python.exe -m services.intelligence.evaluate
.venv\Scripts\python.exe -m services.intelligence.evaluate --live
```

The optional CPU speech environment uses Python 3.12 on Windows. Creating this environment is separate from starting the web service. The commands never read the user's microphone or send reports to an outside service.

```powershell
python -m venv .local/voice-env
.local\voice-env\Scripts\python.exe -m pip install --only-binary=:all: -r services/intelligence/requirements-voice.txt
.venv\Scripts\python.exe -m services.intelligence.voice_model
.venv\Scripts\python.exe -m services.intelligence.evaluate_voice
```

For POSIX use `bin/python` in each environment. Use `RESQ_VOICE_PYTHON` to specify another isolated speech interpreter and `RESQ_VOICE_DIR` to change the weight directory. The model acquisition script checks free space and verifies a pinned revision and file digests. Local speech dependencies and the 76 MB model are optional. If unavailable the recording can still be reviewed manually. This configuration has no hosted fallback.

## Measured results on this laptop

The recorded run used Windows x64, Python 3.12.10 and the CPU. Timestamps are UTC. Sanitized local evidence is under `artifacts/intelligence/`, excluded from Git. The public feed check at 2026-12-19 22:28:21 UTC is in `live.json`. Five providers had fresh fetches. Open-Meteo weather was 801 seconds old at the check. Pune was 19.7 °C and Mumbai was 23.5 °C. Both forecasts had 24 hourly and seven daily rows. The filtered view contained 27 wildfire, 17 earthquake, nine flood and two cyclone observations, including three regional and 52 global records. None were local. The latest SACHET index item was dated December 10 and no qualifying active Maharashtra bulletin was shown. These values describe a single historical check. They are never used as mock application data.

### Controlled regression cases

`tests/intelligence_cases.json` contains 12 synthetic messages, ten labeled pairs, 22 guidance queries and four allocation fixtures. The test cases are purpose-written examples, small and close to the rules under test. They are neither operational data nor a held-out estimate of field accuracy. `metrics.json` records the input file hash, counts and timings. The scoring date is fixed for reproducibility independently of live expiry checks.

|Measure|Observed result|
|---|---|
|Exact extraction of field and source text, micro-averaged|42 matches among 46 expected spans, 42 predictions, precision 1.0000, recall 0.9130 and F1 0.9545|
|Per-language extraction F1|English 0.9333, Hindi 0.9655, Marathi 0.9655 across four cases per language|
|Duplicate baseline using normalized text equality|Two candidates, zero correct among five true pairs. The set includes identical texts from different incidents.|
|Combined duplicate suggestion|Five correct of six proposed and five expected, precision 0.8333, recall 1.0000, F1 0.9091|
|Guidance retrieval|15/15 supported questions returned the expected hazard and language with a publisher and HTTPS citation. All seven unsupported or conflicting questions triggered abstention. These checks measure citation presence and topic relevance. They cannot establish independent clinical or language validity.|

The extractor missed phrasing for people being cut off, a rescue team, warm clothing and a mat. The duplicate method produced a false positive for similar reports involving different landmarks. Read the complete report before acting. No report should be suppressed because the automated checks fail.

|Synthetic allocation case|Greedy unmet|Flow unmet|Greedy Jain index|Flow Jain index|
|---|---:|---:|---:|---:|
|Competing equal demands|5|5|0.50000|0.96154|
|Specialist stock|5|0|0.50000|1.00000|
|Access, transport and time limits|9|9|0.33333|0.33333|
|Empty stock|8|8|Undefined|Undefined|

The solver made no inventory writes. Both methods produced zero detected constraint violations on these cases. Unmet units across the four artificial workloads totalled 27 and 22 respectively. Quantities across unlike resources carry no common humanitarian value. Jain's index uses fractions of outstanding requests filled and is undefined if no units are assigned. The policy encourages broad coverage but does not guarantee optimal fairness or minimize travel times. Recorded core solve times were 0.004–0.052 ms greedy and 0.016–0.149 ms flow. The greedy stage includes constraint matrix construction, which is reused by flow. These single-run times exclude networking, locking and review.

### Speech evaluation

The model is [Systran faster-whisper-tiny](https://huggingface.co/Systran/faster-whisper-tiny), MIT, revision `d90ca5fe260221311c53c58e660288d3deb8d356`. The separate benchmark uses the [Google FLEURS dataset](https://huggingface.co/datasets/google/fleurs), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), revision `86d16aee3bf3cff25a23a354882b8e36a721f9b1`. Source cards were checked 2026-12-19 UTC. See [FLEURS, Conneau et al.](https://arxiv.org/abs/2205.12446). Archive prefixes and reference transcripts are local and excluded from release artifacts. The benchmark takes the first three matching test WAV entries in archive order per language. Audio is resampled for inference. The scorer applies Unicode NFC, case folding, punctuation and whitespace normalization and word-level edit distance against the normalized TSV reference. `voice.json` records IDs, audio checksums, timings and detected languages.

|Test language|Clips|Reference words|Edits|Word error rate|
|---|---:|---:|---:|---:|
|English, US|3|73|12|16.44%|
|Hindi|3|93|95|102.15%|
|Marathi|3|47|51|108.51%|

Insertions can raise word error above 100%. The recognizer misidentified one Marathi clip as Bengali. These are public read-speech examples and do not represent distressed callers. **Hindi and Marathi transcripts are particularly unreliable.** Listen to the original and record corrections. Do not base resource or priority decisions on a transcript. No measured speech result authorizes operational use. A separate synthetic English line from the Windows speech synthesizer was transcribed correctly in isolation. It was excluded from the FLEURS scores.

## Recovery and review

If a model fails, keep the original recording, check the pinned files and interpreter and use the administration retry control after repair. If a feed fails, inspect the provider timestamp and stale label, recheck network and system time and rerun the live evaluation. No external recipient is contacted. The project does not establish rescue readiness, safe routes, personalized hazard probabilities or official affiliation.
