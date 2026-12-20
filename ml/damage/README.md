# Flood-related infrastructure change

This is an exploratory study of the July 2021 flood near Bonn, Germany. It asks whether a fixed color-change rule detects the flooding attributes assigned to **known** road segments and building polygons. The labels establish visible debris or water on roads and proximity to floodwater around buildings. They cannot establish building collapse, internal damage, casualties or road safety.

## Data and rights

SpaceNet on Amazon Web Services. [Datasets, The SpaceNet Catalog](https://spacenet.ai/datasets/). Last modified October 1, 2018. Accessed December 20, 2026 UTC. [SpaceNet 8 challenge and licence](https://www.spacenet.ai/sn8-challenge/), [source label mapping](https://spacenet-dataset.s3.amazonaws.com/spacenet/SN8_floods/Germany_Training_Public/Germany_Training_Public_label_image_mapping.csv), [reference labels](https://spacenet-dataset.s3.amazonaws.com/spacenet/SN8_floods/Germany_Training_Public/Germany_Training_Public_reference.csv), [resolutions](https://spacenet-dataset.s3.amazonaws.com/spacenet/SN8_floods/resolutions.txt). See Hänsch et al., [SpaceNet 8 — The Detection of Flooded Roads and Buildings](https://elib.dlr.de/191307/1/Hansch_SpaceNet_8_-_The_Detection_of_Flooded_Roads_and_Buildings_CVPRW_2022_paper.pdf), CVPR Workshops 2022.

Images and associated dataset layers © SpaceNet Partners, Maxar and [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Adapted images, overlays, derived rasters and data tables are provided under the dataset's [Creative Commons Attribution-ShareAlike 4.0 International terms](https://creativecommons.org/licenses/by-sa/4.0/). Changes include resampling, registration, differencing, color overlays and feature evaluation. Preserve credit, change notices and share-alike terms if redistributing the derivatives. No publisher endorses this method.

## Running locally

From the repository root in PowerShell, with Python 3.12 installed, the complete commands are

```powershell
python -m venv .local/damage-env
.local/damage-env/Scripts/python.exe -m pip install -r ml/damage/requirements.txt
.local/damage-env/Scripts/python.exe -m ml.damage.run
.local/damage-env/Scripts/python.exe -m pytest ml/damage -q
```

For POSIX use `bin/python` in the environment. Alternatively an existing flood environment with compatible dependencies works. The first run uses public HTTPS reads. The default selection is the first six mapping rows and their first matched post image. Pass `--pairs N` for 1–20 development chips. The downloader requires 1 GB of free disk, bounds each chip download to 15 MB and uses two threads. The original files, SHA-256 checksums, source links and fetch times remain under `ml/data/sn8-germany/`. Re-runs reuse verified local assets. Exact observation times are unavailable in the selected metadata. The 2021 flood interval and pre/post product identities are distinct from download times.

## Method

1. Read pre-event imagery at 650 × 650, averaging each 2 × 2 source block. Bilinearly warp the post-event RGB chip to the pre-event EPSG:4326 grid. Pre and post image catalog IDs 10500500C4DD7000 and 10500500E6DD3C00 have published maximum ground sample distances of 0.42 m and 0.70 m. The two dataset validity masks are resampled to the common grid. All-black coverage and pixels outside either mask are excluded.
2. Estimate a residual translation by normalized FFT cross-correlation on difference-of-Gaussian luminance structure. Use padded correlations bounded to 40 output pixels per axis. Accept a shift only with peak-to-standard-deviation ratio at least four, correlation above 0.10 and improvement above 0.015. Below 0.16 correlation flag the scene as weak. This heuristic does not correct perspective, local parallax, sensor changes or vegetation.
3. Subtract the median inter-image offset per channel, smooth signed differences at 1.8-pixel sigma, and average the absolute differences over RGB. Mark values at least 32 on the 8-bit scale. Near-boundary values within five units are yellow in the RGB difference view.
4. Read pixel-space geometries from the released reference CSV. Scale coordinates by one half, buffer road centrelines and polygon outlines with a five-pixel stroke and include building interiors. Skip empty or unlabeled features. Abstain below 70% valid support. Mark a feature if at least 20% of its valid pixels changed. Flag uncertain assignments within five percentage points of this threshold, on weak-alignment scenes, or where coverage is inadequate. Weak-alignment predictions remain in the reported F1 to expose these failures.
5. Compare candidates with explicit True and False feature labels, excluding insufficient coverage. The all-positive comparator calls every evaluated feature flooded. The rule is deterministic and uses no training split. The registration design was refined after inspecting the same six development tiles. These scores are descriptive in-sample evidence only. No geography-independent accuracy estimate is available.

## Results

The CPU run published on 2026-12-20 at 04:19:46 UTC took 11.38 seconds for registration, analysis and output after acquisition. Four tiles received a residual translation. Two had weak alignment. Among 493 valid reference features, 32 lacked sufficient common coverage.

|Feature|Scored / eligible|Positive labels|Positive calls|True positives|Precision|Recall|F1|All-positive F1|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Building|214 / 232|71|181|54|0.2983|0.7606|0.4286|0.4982|
|Road|247 / 261|106|166|73|0.4398|0.6887|0.5368|0.6006|

Both F1 scores fell below the all-positive comparator. View the output as a failure analysis. Broad color differences caused by non-flood changes can look like flooding. Do not use this baseline for dispatch, routing, damage estimates or determining whether any individual is safe.

## Artifacts

- `artifacts/damage/summary.json` contains the version, thresholds, source hashes, counts, metrics, bounds and per-scene quality. `state.json` protects the local viewer from displaying a partial run.
- The six `N-change.tif` files use EPSG:4326. The codes are 0 below threshold, 1 changed, 255 excluded. Five WebP inspection layers per scene show before, registered after, differences, inferred feature flags and reference labels.
- `artifacts/damage-tests.txt` records six passing checks for a known translation, missing data, invalid paths and geometry, F1 arithmetic, output georeferencing, rendered files and private local import.
- The research panel retrieves only the summary and numbered public output layers via `/damage-data/[file]`. Set `RESQ_DAMAGE` to override the default sibling of `RESQ_RESEARCH`. No serving path reaches underlying user records.

## Locally licensed image pairs

Only stage imagery that the project owner has permission to process. No login or provider credentials are read. This separate path performs registration and differencing. It does not publish restricted images or combine them with public benchmarks.

Create a new directory such as `ml/data/incoming/site_01` and place `pre.tif`, `post.tif` and `manifest.json` there. The images must be EPSG:4326, three-channel uint8 GeoTIFFs, up to 64 MB and 16 million pixels each. Supported no-data values are 0, 255 or unset. Both catalog masks and black margins are excluded. Each manifest requires the following fields.

|Key|Content|
|---|---|
|source, license|Nonempty provider attribution and terms or agreement identifier. Never include credentials.|
|event|Event start date in YYYY-MM-DD form|
|permitted_local_analysis|Boolean confirming the actual permission. The software cannot verify legal rights.|
|pre, post|Each contains the file SHA-256 under `sha256` and an ISO date in `observed`. When exact dates are unavailable supply a documented catalog relationship under `timing_reference`.|

Run `python scripts/resq.py import-pair site_01`. The aligned, unvalidated mean absolute RGB change raster and provenance are stored privately under `ml/runs/restricted/site_01`. A value of −1 marks excluded pixels. The importer refuses to replace an existing result. The test uses a permitted public SpaceNet pair in a temporary directory and verifies the output mask and digest. Gated imagery was never acquired.
