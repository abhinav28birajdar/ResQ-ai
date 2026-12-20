# High river flow, one day ahead

Run `python scripts/resq.py outlook` from the repository root. This optional CPU study reads five fixed river and weather cells from public sources, verifies cached inputs, retrains and replaces `artifacts/research/outlook.json`. The web research page reads that file on demand. Training has no access to reports. Rerun manually for reproduction. New date ranges require a new evaluation protocol.

## Outcome and evidence

For a UTC date, the positive label is simulated daily discharge above the local 95th percentile from 2014–2017. Previous discharge relative to this reference, previous one- and three-day changes, rain yesterday and summed over seven prior days, annual sine and cosine, elevation and coordinates are inputs. No target-day rain or discharge enters the features. A rolling test day may use earlier measurements from the same held-out site. Missing windows are excluded. The fallback is to withhold the estimate without seven days of history or a valid reference.

The historical daily inputs come from [Copernicus GloFAS via Open-Meteo](https://open-meteo.com/en/docs/flood-api) and [ECMWF ERA5 via Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api). Data are used with [CC BY 4.0 attribution](https://creativecommons.org/licenses/by/4.0/), modified by temporal aggregation, normalization and classification. See [provider terms](https://open-meteo.com/en/terms). Accessed 20 December 2026 UTC. The source files in `ml/data/outlook` record UTC dates, units, locations and hashes. The returned weather elevation is in metres. River discharge is in m³/s and precipitation in mm. Grid cells can differ between providers. A city-centre cell can represent a different river than a local gauge. No gauge observations were used.

|Role|Geography|Interval|
|---|---|---|
|Fit|Guwahati, Varanasi, Vijayawada|2018–2020|
|Select threshold and inspect feature importance|Surat|2021–2022|
|Held out|Pune|2023–2024|

A histogram gradient boosting classifier handles nonlinear interactions in tabular data on two CPU threads. The fit uses seed 27, 90 iterations, at most seven leaves and learning rate 0.065. F1 on Surat selected 0.25 among 19 candidate thresholds. The baseline predicts the previous day’s binary label. The Pune reference was 298.23 m³/s. There were 51 positive days out of 731.

|Method|Precision|Recall|F1|Brier score|
|---|---:|---:|---:|---:|
|Previous state|0.80392|0.80392|0.80392|0.027360|
|Boosted trees|0.82692|0.84314|0.83495|0.023309|

The dashboard displays the daily scores and the effect of permuting each input on validation Brier score, averaged over four shuffles. Importance can be shared between correlated variables. The results depend on serial correlation, a single holdout and retrospective inputs. The apparent gain has no established statistical significance. Scores are uncalibrated. Reanalysis can be revised after the forecast origin. A high flow day does not demonstrate inundation or human impact. No live warning, severity rating, dispatch priority or shelter recommendation uses these outputs.

Run `.mlvenv\Scripts\python.exe -m pytest ml/tests/test_outlook.py -v` to check future exclusion and time and geography separation.
