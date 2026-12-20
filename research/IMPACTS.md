# Historical event severity in the India Flood Inventory

## Study design

This is a separate retrospective classification experiment. Among completed Indian flood inventory events with **at least one explicitly reported death**, could a small model distinguish records with five or more deaths? Five is a declared study threshold without official status. It has no clinical or dispatch meaning. The unit is an inventory event. The horizon is the end of that event. This study estimates neither whether an event will cause a death nor how many people need rescue.

The source is M. Saharia, IIT Delhi, [IFI-Impacts v3, Zenodo, 2024](https://doi.org/10.5281/zenodo.11275211). Its [record metadata](https://zenodo.org/records/11275211/export/json) declares [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [inventory research paper](https://doi.org/10.1007/s11069-021-04698-6) describes the earlier source collection. Accessed 20 December 2026 UTC. This study filters the records, converts dates and categories, derives features and publishes aggregate results. No individual casualty narrative, report location, private exercise data or row-level prediction is exported.

Run `python scripts/resq.py impacts`. Code is in `ml/impacts.py`. The first run downloads a 1,801,579-byte CSV into `ml/data/impacts`. The SHA-256 is `ef9ab2cd0db7bf917dcc22c7cb094ec599f5013ef1b96ba525d816f26ff1b108`. Any change to this input requires a fresh review. The machine-readable results in `artifacts/research/impacts.json` carry the source, digest, retrieval time, configuration, evaluation and exclusions. `python scripts/resq.py impacts` reruns the complete small fit. No deployment checkpoint or automatic update is produced.

## Population and exclusions

The inventory contains 6,876 unique event IDs. Its severity and coordinate columns are blank in this revision. No genuine zero fatality count was available. We excluded 3,106 events without positive counts. A further 2,221 fell outside the fixed state and date windows or lacked a single eligible state code. One had an unusable date and 77 lacked usable district codes. These omissions preclude estimating population risk. The remaining 1,471 records were separated before fitting.

|Partition|State coverage|Years|Records|At least five reported deaths|
|---|---|---|---:|---:|
|Fit|Other single states|1967–2010|1,199|700|
|Threshold and importance|Assam, Rajasthan, Kerala|2011–2015|64|27|
|Held out|Maharashtra|2016–2023|208|34|

An event must begin and end within the partition. Duplicate event IDs stop the run. Inventory identifiers, free-text casualty descriptions, reported injury counts, displacement, damages, state names and outcome values never enter the model. Features are the number of distinct listed districts, duration in days, sine and cosine of start month, and three flags for rain, flash or landslide terms in the recorded cause. Geographic extent and recorded duration can become available only after the event. Matching a historical storm to multiple reports remains a possible source of dependence. The state and year holdout limits direct overlap. No coordinates were imputed to attach unrelated weather.

## Results and interpretation

We used a histogram gradient boosting classifier with seed 27, 60 iterations, five leaves, learning rate 0.06, minimum leaf size 30 and L2 regularization 2. We selected a cutoff of 0.35 on validation F1 from 19 candidates in increments of 0.05. The baseline uses the fraction of training records meeting the criterion with a 0.5 cutoff. It flags every held-out record. Brier score measures squared error of raw model output against the binary label. Model scores lack independent calibration.

|Held-out method|Precision|Recall|F1|Brier|
|---|---:|---:|---:|---:|
|Training prevalence|0.16346|1.00000|0.28099|0.313443|
|Boosted trees|0.36620|0.76471|0.49524|0.169176|

The model flagged 71 records, of which 26 met the criterion. It missed eight of the 34 eligible high-count records. Validation permutation importance, measured by the mean Brier increase over six shuffles, ranked district count first (0.0334), duration second (0.0170) and a rain mention third (0.0165). These associations are specific to the sample. The positive fraction changed from 58.4% in training to 16.3% in the holdout. Shifts in coverage, reporting granularity and geography can explain differences. No operational use, automatic prioritization, area ranking or claim of generalization to live incidents is warranted. Independent consented outcomes would be needed for a different study matching local reports, satellite products and response decisions.
