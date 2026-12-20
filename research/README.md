# Flood research package

[Study draft](PAPER.md) · [Data and model cards](CARDS.md) · [Presentation and demonstration](DEMO.md) · [Road and building exposure](../ml/damage/README.md) · [Indian river study](../ml/outlook/README.md) · [Historical human impacts](IMPACTS.md)

This optional CPU workflow is isolated from operational data. The web app reads only published local artifacts. No training process, credentials, contacts or GPU are required for ordinary reporting.

## Reproduce on Windows

Use Python 3.12 from the repository root. Create the environment only when absent. The isolated lock targets the Windows CPU wheels used in this run.

```powershell
if (-not (Test-Path .mlvenv/Scripts/python.exe)) { python -m venv .mlvenv }
$py = '.\.mlvenv\Scripts\python.exe'
& $py -m pip install --timeout 120 -r ml/requirements.txt
& $py -m pip check
& $py -m ml.run data-small
& $py -m ml.run train-smoke
& $py -m ml.run train --threads 2 --seed 27 --epochs 6 --steps 32 --step 2
& $py -m ml.run validate
& $py -m ml.run evaluate
& $py -m pytest -q ml/tests
& $py -m ml.figures --out artifacts/research/comparison.svg
```

The first commands need internet access. Re-runs reuse byte-verified downloads. On other platforms install a compatible CPU-only PyTorch distribution first and inspect the resolver plan. Do not assume the Windows wheel budget applies to CUDA-enabled Linux wheels. Set aside several GiB for the environment and installation cache. Public input files occupied under 130 MiB in the local run. PyTorch uses at most two CPU threads by default. The local study recorded a peak resident working set near 580 MiB. Close other heavy workloads when free memory is low.

## What runs

| Task | Behavior |
| --- | --- |
| `data-small`, `data-full` | Fetch 4 or 10 public scenes and matching covariates, then check scene IDs, dates, splits, georeferencing, input hashes and codes. |
| `assets` | Fetch the Ukerewe delineation vector package. The normal data tasks also call it. |
| `train-smoke` | Four scenes, 40 m grid, four optimizer steps per learned method. Exercises I/O and publishes a labeled smoke run. |
| `train` | Rebuild the ten-scene local experiment. Defaults reproduce the paper configuration. Choose a 10, 20 or 40 m output grid with `--step 1`, `2` or `4`. The 10 m profile uses more memory. The full 509-scene corpus has not been downloaded or trained. |
| `validate` | Recheck the last profile's input scenes locally. |
| `evaluate` | Verify checkpoints and inputs, rerun inference and validation-only calibration, score the holdout, run ablations, refit the small terrain baseline and export georeferenced layers. No segmentation retraining. |
| `ml.figures` | Convert local-profile aggregate metrics into the study SVG. The script checks the paper sample size and axis bounds. |

`ml/data` stores source files and JSON sidecars. Keep their original paths and sidecars together for an offline repeat. `ml/runs/smoke` and `ml/runs/local` hold separate checkpoints, summaries and raster outputs. Each training run overwrites that profile's checkpoints. Stop with Ctrl+C and rerun the same command to retrain from the fixed seed. The downloader resumes partial HTTP responses only on confirmed ranges. Interrupted training does not resume optimizer state. `ml/runs/current.json` identifies the last fitted profile for evaluation. Checkpoints are loaded with PyTorch's restricted weights loader and verified against locally stored hashes. Only use trusted project inputs.

The local web route `/research-data/latest.json` serves the last successful run unless a newer failure has been recorded. It reads `artifacts/research` or an absolute `RESQ_RESEARCH` override. The allowlist contains that JSON, five preview PNGs and three GeoTIFFs. The independent river comparison at `/research-data/outlook.json` requires `python scripts/resq.py outlook`. The paired infrastructure study uses `/damage-data/summary.json` after `python scripts/resq.py damage`. The independent event study uses `/research-data/impacts.json` after `python scripts/resq.py impacts`. All three commands can run while the web app is open. A missing run returns 404 and a newer failed run returns 503. Successful reruns supersede failure records. Record snapshots before switching profiles. To show the full study after a smoke run, rerun the documented training command. Do not copy this folder into public deployments.

## Verification record

The Windows run used Python 3.12.10 and PyTorch 2.16.0+cpu. The smoke run and ten-scene training completed. The ten-scene manifest was preserved as `artifacts/research/training.json`, SHA-256 `03ff1d95418a5d528c1359cd4b4aebba9bb62fa7ef85dea7106dc54bd5a26320`. An independent inference pass from the saved checkpoints reproduced all five F1 scores and the byte hashes of all eight PNG and GeoTIFF outputs. This pass included the infrastructure overlay. Its manifest was `artifacts/research/latest.json`, SHA-256 `785a80a092cc3160656bc789223cd00e4b18084e111255a1e9e34e9c4ce1ad6e`. Timing, retrieval and publishing timestamps change between runs. Neither hash is an expected checksum for a new run.

`ml/tests/test_study.py` checks mask codes, geometry alignment, future and cross-region leakage, data removal, an independent metric example, and the pipeline through reloading the masked model and matching its saved scores. The integration test skips when artifacts have not been published. Check for a genuine pass after training. Local evidence lives in `artifacts/research/tests.txt`. Browser rendering is verified separately in the application suite.

On network failure retry the relevant data task and check the provider’s usage limits. On checksum errors isolate the mismatched file and its sidecar, then reacquire from the pinned source. Investigate a changed provider schema or mask code before updating the reader. A sensor mismatch, missing source, incomplete week or invalid grid stops ingestion. Deliberate source outages are simulated only inside evaluation. No source outage triggers automatic substitution of a live hazard forecast.
