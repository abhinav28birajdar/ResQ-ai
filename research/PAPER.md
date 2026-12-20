# ResQ AI — An Uncertainty-Aware Multimodal Artificial Intelligence Framework for Flood Detection, Disaster Severity Assessment and Humanitarian Decision Support

Research draft · Local pilot · 20 December 2026

## Abstract

A disaster dashboard needs to show where a model fails as clearly as where it works. This pilot compared five approaches to extracting non-permanent surface water from historical Sentinel-2 imagery, including two methods with environmental context. Seven events supplied training data, two supplied validation data and one later event supplied the geographic holdout. On 107,668 scored pixels near Ukerewe, Tanzania, a compact transformer achieved F1 of 0.691. A calibrated spectral index achieved 0.673. Fusion with missing-input training, availability masks and reliability weighting reached only 0.284. The masked model missed 10,590 of 12,841 positive pixels. A weak result on one scene neither supports operational use nor establishes the relative ranking across regions. The human-reviewed reporting workflow remains independent of the experiment.

## Problem and prior work

A flood can disrupt roads, electricity and communications before imagery is available. Satellite data can support review, but observed water, damage to infrastructure and unmet human needs are different targets. Verification is especially important when local reports are incomplete or a sensor is unavailable.

[Portalés-Julià et al. (2023)](https://doi.org/10.1038/s41598-023-47595-7) published a global optical flood-mapping study with WorldFloodsv2. Its associated [ML4Floods workflow](https://github.com/spaceml-org/ml4floods) links flood products, satellite processing and model evaluation. [Copernicus Emergency Management Service Rapid Mapping](https://mapping.emergency.copernicus.eu/about/rapid-mapping-portfolio/) produces event-specific reference and impact information. These resources motivate the use of real event scenes and separate operational review. The experiment adopts the encoder-decoder skip connections of [Ronneberger et al. (2015)](https://arxiv.org/abs/1505.04597) and the patch-based self-attention idea of [Dosovitskiy et al. (2020)](https://arxiv.org/abs/2010.11929) in small CPU architectures. [Guo et al. (2017)](https://proceedings.mlr.press/v70/guo17a) motivate measuring calibration separately from accuracy.

The question for this implementation is whether explicitly modeling source availability and reliability improves a small model on an unseen region. The hypothesis was higher F1 and lower Brier error than ordinary fusion, with degraded-source behavior recorded separately. No priority or novelty claim follows from this design.

## Data and methods

The [data card](CARDS.md) describes source rights and the sample. The split respects each selected image’s published assignment. EMS activation IDs and buffered geographic bounds are checked before creating overlapping training patches. All training and validation observations precede the May 2020 holdout. No private reports or simulated citizen labels enter training. The test scene was handled in an earlier smoke pass. The local profile uses a different, prespecified optimization budget. Both results are exploratory and a new blind test is needed before any generalization claim.

| Split | Events | Valid pixels | Positive pixels |
| --- | ---: | ---: | ---: |
| Train | 7 | 692,139 | 57,075 |
| Validation | 2 | 390,866 | 13,808 |
| Test | 1 | 107,668 | 12,841 |

The target is water labeled by WorldFloodsv2 in clear, scored pixels outside the provided JRC permanent class. A positive can include seasonal water. Six Sentinel-2 channels and a modified normalized difference water index (MNDWI) are resampled to a projected 20 m grid. For fusion, bilinearly interpolated relative terrain and seven-day prior precipitation supply extra channels. Static topography uses the publicly available DEM release. Its release postdates these events, and the exact survey vintage is unresolved. ERA5 is a retrospective reanalysis. This design cannot demonstrate real-time availability or forecasting skill.

All four learned models used the same NumPy sampling seed of 27, batches of four 64 × 64 patches, 32 steps per epoch and six epochs. AdamW used a learning rate of 0.003. Weighted binary cross entropy gave positive pixels a factor of three. Each fusion model trained with random source removal. Masked fusion additionally used explicit presence indicators, brightness-based downweighting, age-conditioned rainfall decay and simulated age perturbations. Details and code links appear in [the model card](CARDS.md).

Each model’s raw score, including MNDWI, was passed through a validation-fitted logistic mapping. The validation operating point maximized F1. All methods were scored on identical valid test pixels before applying deferral. Ten equal-width score bins produced expected calibration error (ECE), weighted by pixel count. The Brier score is the mean squared error of the mapped score against the binary reference. The 95% percentile intervals use 500 bootstrap resamples of spatial blocks 64 pixels wide. Intervals describe within-scene variability only.

## Results

![F1 and expected calibration error across five approaches](comparison.svg)

| Method | Precision | Recall | F1 / Dice | IoU | Brier | ECE | Inference ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MNDWI | .718 | .634 | .673 | .507 | .0637 | .0534 | .65 |
| U-Net | .718 | .524 | .606 | .434 | .0711 | .0590 | 553 |
| Transformer | .673 | .711 | .691 | .528 | .0646 | .0469 | 331 |
| Early fusion | .752 | .525 | .619 | .448 | .0713 | .0628 | 700 |
| Masked fusion | .743 | .175 | .284 | .165 | .1061 | .1081 | 817 |

Timing is one inference pass from the training manifest. MNDWI timing covers retrieval of a precomputed index, excluding index construction and thresholding. Neural timings cover patch assembly, forward pass and reassembly, excluding preprocessing and calibration. Hardware and assumptions appear in [the run record](README.md). The transformer F1 interval of .607–.763 overlaps the spectral baseline’s .600–.744 interval. A comparison based on one scene does not establish superiority.

### Missing and conflicting evidence

| Masked fusion condition | Full F1 | Brier | Accepted pixels | Accepted F1 |
| --- | ---: | ---: | ---: | ---: |
| All inputs | .284 | .1061 | 95.8% | .174 |
| No rainfall | .210 | .1091 | 96.7% | .098 |
| No terrain | .362 | .1024 | 94.6% | .286 |
| No weighting | .283 | .1061 | 95.6% | .172 |
| No availability channels | .255 | .1074 | 96.2% | .146 |
| No calibration | .284 | .0586 | 96.8% | .153 |
| Rainfall aged 14 days | .341 | .1036 | 95.1% | .254 |
| No optical evidence | .000 | .1184 | 0% | Deferred |
| Conflicting MNDWI | .029 | .1172 | 0% | Deferred |

These are test-time interventions on one fitted model. Full F1 measures even the rejected pixels to expose model failures. Accepted F1 excludes them. Removing calibration preserves the decision boundary by mapping the cutoff back to the original score scale. The 0.05 rejection margin then operates in that scale. Removing terrain improved F1 in this scene, and validation calibration increased the Brier score. The masked model placed 103,873 scored pixels in its bottom bin. Their mean score was .0057 but the actual water fraction was .0967. Validation prevalence of 3.53% versus test prevalence of 11.93% is one plausible contributor. Controlled multi-region evaluation is required to isolate causation. Deferring near-threshold cases left many confident misses. A low ambiguity score alone is unsafe as evidence of correctness.

### Humanitarian interpretation

A separate histogram gradient boosting classifier used elevation, prior rain and scene coordinates. It scored .1093 Brier against .1052 for a constant training-prevalence baseline. The test scene has constant rainfall and center coordinates. Within-scene permutation cannot establish their utility. This retrospective task provides no estimate of future flood occurrence.

An independent overlay used the [Copernicus Emergency Management Service (© 2020 European Union), EMSR438 Ukerewe (AOI06) Delineation Map](https://mapping.emergency.copernicus.eu/activations/EMSR438/). Of seven built-up polygons and 288 road segments, one polygon and four segments touched at least one retained candidate-water pixel. Thirteen segments had no scored pixels. Intersections depend on mapping resolution and positional error. They establish neither damage nor road accessibility. Humanitarian severity requires reviewed outcomes such as affected persons, sustained loss of access and shortages. No such matched labels were available for the imagery. Dispatch and public alerts require human decisions.

### Three independent extensions

The [Indian river study](../ml/outlook/README.md) tested a separate target. Could prior simulated discharge and reanalysed rain identify a high-flow day one UTC day ahead? A boosted tree ensemble selected on Surat achieved 0.835 F1 against 0.804 for carrying forward the previous state on 731 Pune days in 2023–24. The reference was the local 2014–17 discharge 95th percentile. The apparent gain concerns a simulated hydrological time series. It cannot establish skill for actual inundation or losses. Revised reanalysis and the small number of positive days limit interpretation.

The [paired-image study](../ml/damage/README.md) registered six pre- and post-event SpaceNet 8 image pairs from the 2021 German flood. The fixed change rule produced F1 of 0.429 for buildings and 0.537 for roads, below the respective all-positive baselines. Exposure labels, registration error and unrelated optical changes limit its use. The [event severity experiment](IMPACTS.md) used [IFI-Impacts v3](https://doi.org/10.5281/zenodo.11275211) from IIT Delhi. Among completed events with positive fatality counts, the target was five or more recorded deaths. A boosted classifier using event duration, calendar month, district count and cause indicators reached 0.495 F1 on 208 Maharashtra records versus 0.281 for the training-prevalence baseline. Only 26 of 71 flagged cases met the criterion. Missing values, historical reporting differences and the use of completed event summaries preclude prospective interpretation.

These studies are independent of the segmentation study. We report their metrics separately because their targets, sampling units and regions differ.

## Limitations, ethics and future work

The ground truth can be temporally offset from the optical image. The evaluation relies on reference-provided cloud and coverage masks. Training scenes were selected for manageable size and non-overlap. One Indian training scene does not validate a model in India. Nearest-neighbor label downsampling, sparse elevation, coarse precipitation, unobserved land-cover differences, correlated pixels, one seed and one held-out region limit inference. Repeated review of a test scene risks adaptation. Model access is limited to a retrospective research view, with no direct write path into incident priority, evacuation guidance or alerts.

Next work should preregister several untouched geographic and temporal holdouts, evaluate Indian monsoon events with reviewed labels, add temporally aligned radar, audit permanent-water history, measure sensor outage behavior per model and fit calibration on a broader distribution. Controlled severity studies require separate consent, de-identification, bias review and independent local oversight. The pilot did not support the hypothesis of improved masked fusion.

All cited sources were consulted on 19–20 December 2026. The [reproduction guide](README.md) identifies the machine-readable manifests, training settings, figures and checksums.
