# Argus: Construction Change Review Queue

**Team:** Argus. **Challenge 2** of the UZSpace Hackathon 2026 (Tashkent, 5–6 December 2026), official title "Illegal Construction Monitoring: Monitoring Potentially Unpermitted Construction". The product itself only reports physical change that requires review.

![The Argus review queue: ranked sites, the map with the two task images, and the site card](docs/screenshot.jpg)

> Argus helps municipal construction and cadastral inspectors decide which sites to visit first, using a two-date
> Sentinel-2 change rule confirmed by a 149-scene Sentinel-2 time series, checked on 26 held-out reference points.

Every alert has `status = requires_review`. Imagery shows physical change only; nothing here says whether work is approved.

**Demo video (2:56):** [https://youtu.be/E6kG3l6IMU0](https://youtu.be/E6kG3l6IMU0)

## Team and roles

| Member | Role | In this project |
|---|---|---|
| **Arslan Djemilov** | Team lead, AI/ML engineer | Change detection, time-series confirmation and dating, dashboard and 3D site view |
| **Sardorbek Bozorov** | Analyst, product manager, mathematician | Priority score, inspector scenario, 26-point sample check and evidence audit, pitch |

Arslan has two years of AI/ML experience, won the SQB and GDB hackathons, and works at SQB as an AI engineer and
product owner on an AI product for the bank.

## What it does

Two images can say that a surface changed. They cannot say whether a field was harvested or a site was cleared.
Between 17 August 2023 and 16 August 2025 a fifth of the pilot area looks different, and most of that is farming.
Argus, the hundred-eyed watchman, never closed all his eyes at once: this project looks at every pixel through
**149 cloud-free Sentinel-2 observations** (2022–2026), puts the changes where vegetation never came back at the top of the queue,
dates when each of them started, and keeps everything else in the queue at lower priority with the reason written out.

| Result (pilot area 527 km², MMU 1,000 m², EPSG:32642) | |
|---|---|
| Candidate sites in the review queue | **9,139 sites, 10,215 ha** |
| Tier 1, confirmed by the time series (ranked first) | **1,067 sites, 1,250 ha** |
| Tier 2, lower priority: land already bare before Period 1 | 2,819 sites |
| Tier 2, lower priority: vegetation returned in 2026 | 5,253 sites |
| Sample check, 26 validation points | **9 supported · 1 false positive · 1 missed · 9 correctly unchanged · 6 uncertain** |
| Same check counting tier 1 only | 2 supported · 0 false positives · 8 missed |

## Quick start

### With Docker (recommended)

The whole platform is one image: the dashboard and the detection pipeline. Only Docker is needed.

```bash
git clone https://github.com/arslan15114/Argus_hackathon_MVP.git
```

```bash
cd Argus_hackathon_MVP && docker compose up --build
```

Open `http://localhost:8000`. The interface is in English, Russian and Uzbek (switch in the top bar).

#### What happens on the first start

`docker compose up` starts two services: `argus` serves the dashboard, and `frames` downloads the sharp imagery by itself. Nothing has to be run by hand.

| When | What you see |
|---|---|
| Right after the build | The dashboard works at once on the Sentinel-2 data committed in this repository: the review queue, the greenness view, the vegetation chart, benchmarks and exports. The map shows Sentinel-2 at 10 m with the note "The sharp basemap is not loaded". |
| During the next 15 minutes or so | `frames` downloads 210 MB once: a sharp basemap of the whole area on five dates (2022 to 2026) and the sub-metre frames of the top 60 sites. It needs the internet, with access to `wayback.maptiles.arcgis.com` and `metadata.maptiles.arcgis.com`. |
| When its log ends with `done` | Reload the page. The whole map is sharp on every date, the film strip of dates appears under the map and the 3D dossier opens. The files stay in `app/data/`, so every later start is instant and needs no internet. |

Check the download, or repeat it if the network failed:

```bash
docker compose logs frames
```

```bash
docker compose run --rm frames
```

The sharp imagery is for display only and is not stored in this repository (Esri terms). Without it nothing in the results changes: detection, the queue, the metrics and the sample check use Sentinel-2 alone.

To re-run the method inside the container, unpack the challenge data pack to `data/uzspace_ch2_new_tashkent_pack/` and use:

```bash
docker compose run --rm argus pipeline
```

```bash
docker compose run --rm argus detect
```

```bash
docker compose run --rm argus inspect 41.2907 69.4843
```

`pipeline` is the full run from the data pack (downloads the Sentinel-2 series, about 2.3 GB). `detect` repeats detection
and the dashboard export on the existing cube (about 30 s). `inspect` prints the rule trace for any point of the pilot
area, the site and tier it falls in, and saves a figure to `work/` (about 4 s). `docker compose run --rm argus help`
lists everything. Results land in `outputs/` and `app/data/` of this folder, exactly as in a run without Docker.

Checked: `detect` in the container reproduces the committed `review_queue.csv`, `summary_metrics.csv`,
`validation_results.csv` and every dashboard file byte for byte, and a GeoPackage with the same 9,139 sites,
attributes and geometry.

If port 8000 is taken, start with another one: `ARGUS_PORT=8080 docker compose up`.

### Without Docker

View the dashboard with the results committed in this repository (no data download needed):

```bash
cd Argus_hackathon_MVP/app && python3 -m http.server 8000
```

Open `http://localhost:8000`.
The sharp basemap and the 3D dossier need the imagery, which is not redistributed here: `python3 src/basemap.py` and `python3 src/site_assets.py 60 --no-series` download it (see "Reproduce").

Check any location live (after the "Reproduce" steps 1–5):

```bash
python3 src/inspect_point.py 41.2907 69.4843
```

It prints the rule trace for that point, the site and tier it falls in, and saves a figure with both images and the full NDVI series. About 4 seconds.

## Outputs

All files are in [`outputs/`](outputs/):

| File | Content |
|---|---|
| `summary_metrics.csv` | Template metrics (site count, total area in m² and ha, five diagnostic counts) plus tier counts and the tier-1-only diagnostic |
| `review_queue.csv` | All 9,139 post-MMU sites: template columns, then `tier`, `change_type`, `confidence`, `sensors_used`, onset dates and the evidence numbers |
| `candidate_sites.gpkg` | All 9,139 site polygons, EPSG:32642, same `site_id` |
| `validation_results.csv` | One row per validation point: `point_id`, `suggested_label`, `model_output`, `category`, then the matched site, its tier, the tier-1-only category and a rule trace |
| `review_queue.geojson` | The same queue with polygons in EPSG:4326 |
| `ai_site_readings.json` | AI readings of the 60 highest-priority sites (see "AI disclosure") |
| `run_info.json` | Funnel counts and the parameters of this run |
| `benchmark.csv` | Classical two-date baselines against the Argus steps on identical terms (see "Benchmarks") |
| `boundary_stability.csv` | How the confirmed area changes when each threshold is moved (see "How exact the outlines are") |

### Dashboard ([`app/`](app/), static, no server-side code)

Five tabs, three languages (English, Russian, Uzbek). Leaflet, three.js and the fonts ship with the app, so it runs offline.

| Tab | What it shows |
|---|---|
| **Review queue** | The working screen. Left: the ranked sites, each with a thumbnail, what is there, since when the ground is bare and its area; the confirmed tier and the lower-priority tier; filters; keyboard stepping (`J`/`K`). Centre: the map and, under it, the greenness of the selected site on every date with the dated start. Right: the site card. |
| **3D dossier** | An extra view for 59 of the top 60 sites: every sub-metre capture since 2022 as the ground of a 3D scene that can be played in time, the site boundary raised as a lit outline, and structure footprints raised where they were outlined. A card says which layer is a fact and which is an estimate. |
| **Benchmarks** | The comparison with classical two-date methods (see below), the AI components, measured run times, and a button that opens the 34 reference points on the map with their evidence sheets and our reading of each. |
| **Who it serves** | Four views drawn from the same queue, with nothing added to detection: the ranked sites for inspectors; green land cleared for good in the order it happened, for land protection; hectares cleared per square kilometre since January 2024, for utilities and planners; everything cleared within two kilometres of a point, for banks and developers. Plus the plan for the next three months. |
| **How it works** | The four steps, how a site outline appears (no neural network draws it), the models used, parameters, limits and the output files. |

The map of the review queue has three views:

| View | What it shows |
|---|---|
| **Timelapse** (default) | The same place on five dates, 2022 to 2026, as a film strip under the map. The imagery is a sharp basemap of the whole area (Esri World Imagery archive, 2.5 m per pixel) that `src/basemap.py` stores locally once. The dates are archive release dates; capture dates are in the site card. Display only: detection uses Sentinel-2. If the local basemap is missing the map uses online tiles, and offline it falls back to Sentinel-2. |
| **Sentinel-2: 2023 \| 2025** | The two images of the task, 17 August 2023 and 16 August 2025, at 10 m, with a divider and the acquisition dates on the map. |
| **Greenness** | The seasonal greenness peak of summer 2023 against summer 2026, with a divider: what the second step of the method tests. |

The site card gives a one-sentence verdict, before and after sub-metre photos with capture dates, an AI reading of them (top 60 sites, labelled), a rule-based next step, the composition of the priority score with its written reason, the two Sentinel-2 images and the record. *Plan a visit* and *Not construction* are kept in the browser; *Export visit list* writes a CSV for the field team. The exported `status` is always `requires_review`.

The Uzbek text was machine-translated and should be checked by a native speaker.

## Benchmarks

`python3 src/benchmark.py` (or `docker compose run --rm argus benchmark`) runs classical two-date methods and the Argus
steps on identical terms: the same validity mask, the same grouping (8-connected, MMU 1,000 m²) and the challenge
matching rule on the 26 validation points. Baseline thresholds come from the 8 development points with one recipe
(the midpoint between the highest unchanged point and the lowest changed point above it).

| Method | Sites | Flagged area | Share of the area | Supported | False positives | Missed | Correctly unchanged | Uncertain |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Organisers' example baseline (reported, not re-run) | 6,340 | 11,186 ha | 21.2% | 7 | 0 | 3 | 10 | 6 |
| NDVI differencing (drop ≥ 0.15) | 7,315 | 11,163 ha | 21.2% | 9 | 2 | 1 | 8 | 6 |
| Change vector magnitude (≥ 0.082) | 8,625 | 25,717 ha | 48.8% | 10 | 4 | 0 | 6 | 6 |
| Spectral angle (≥ 6°) | 9,162 | 24,250 ha | 46.0% | 10 | 4 | 0 | 6 | 6 |
| **Argus step 1** (angle and no vegetation at Period 2) | 7,551 | 10,288 ha | 19.5% | 9 | 1 | 1 | 9 | 6 |
| **Argus tier 1** (confirmed by the time series) | 1,067 | 1,250 ha | 2.4% | 2 | 0 | 8 | 10 | 6 |
| **Argus review queue** (tier 1, then tier 2) | 9,139 | 10,215 ha | 19.4% | 9 | 1 | 1 | 9 | 6 |

Spectral angle and change magnitude find all 10 reference changes but flag almost half of the area and 4 of the 10
unchanged points. Argus step 1 finds 9 with 1 false positive on a fifth of the area. The time series then gives what
two images cannot: tier 1 is 2.4% of the area with no false positive and a start date for every site. On its own it
would count 8 reference changes as missed, so the rest of step 1 stays in the queue below it.

This is a sample check on 26 points whose labels are not expert-verified, not area-wide accuracy. The organisers' row
is quoted from their pitch training. The script stops if its Argus row disagrees with `summary_metrics.csv`.

## Method

1. **Two-date rule (data pack rasters).** Spectral angle between the six-band spectra of the two dates ≥ 6° and NDVI on Period 2 ≤ 0.30.
   The spectral angle reacts to a change of surface type and ignores overall brightness, so illumination and soil-moisture differences matter less than with a brightness or NDVI difference.
2. **Time-series confirmation.** For each growing season (March–October) the seasonal NDVI peak is the second-largest cloud-free value.
   A pixel is confirmed when the peak of 2022–2023 is ≥ 0.45 (the land carried vegetation), the peak of 2026 is ≤ 0.35
   (vegetation did not return) and the loss is ≥ 0.25.
3. **Sites and tiers.** Pixels are grouped 8-connected into polygons; polygons under the MMU are removed. No buffer merge, no splitting.
   - **Tier 1, `confirmed`:** two-date change and confirmation. Ranked first.
   - **Tier 2, `bare_before`:** two-date change on land with no seasonal vegetation before Period 1. The vegetation series can neither confirm nor reject it (this is where new structures on already-bare land would be).
   - **Tier 2, `regrew`:** two-date change where vegetation is back in 2026: what harvested, ploughed and fallow fields do.
4. **Onset dating (tier 1).** A two-segment mean-shift model on each pixel's NDVI series gives the date when vegetation dropped for good.
   The site onset is the median over its pixels; the 10–90% range is reported as `onset_from` / `onset_to`.
5. **Priority.** Tier 1: `score = 0.35·area + 0.30·recency + 0.20·green_loss + 0.15·road`, each term scaled to 0–1:
   area on a log scale (0.1 ha → 0, 100 ha → 1); recency of the onset inside the window (works that started close to Period 2 are the ones
   an officer can still meet at an early stage); the seasonal peak before the change (loss of productive cropland or green cover);
   distance to the nearest OSM trunk, primary, secondary or tertiary road (0 m → 1, 1 km → 0).
   Tier 2 follows every tier-1 site: `bare_before` first, then `regrew`, each by area and road access.
   `priority_reason` is generated per site from these numbers for all 9,139 sites.

`confidence`: **high** when the onset is inside the window and the 2026 peak is ≤ 0.25; **uncertain** for tier 2 and for tier-1 sites whose vegetation loss began more than
60 days before Period 1; **medium** otherwise.
`change_type`: `earthworks` when the Bare Soil Index on Period 2 is ≥ 0.05, else `other`. We do not claim to separate buildings from paving at 10 m.

### Why this method and not a simpler baseline

A two-date spectral rule alone is fast and auditable, and it is our step 1. On its own it flags 19.5% of the area, almost all of it cropland,
so the top of the queue is decided by polygon size. The time series costs one extra download (2.3 GB, a few minutes) and adds three things a
two-date rule cannot give: a physical reason to rank a site first (vegetation never came back), a start date, and a written reason for every lower-priority site.
Nothing is trained, so there is no model to distrust: every decision is a threshold that can be read in `PRM` at the top of `src/detect.py`.

### How false positives are handled

| Source | What happens |
|---|---|
| Crop harvesting, ploughing, fallow, crop rotation | Pass the two-date rule, fail the confirmation because the seasonal peak returns. They stay in the queue as tier 2 `regrew`, below all confirmed sites, with that reason in `priority_reason`. |
| Soil moisture and brightness differences on bare land | Tier 2 `bare_before`, below all confirmed sites. |
| Phenological drying, illumination | The spectral angle ignores brightness; seasonal peaks use the whole season, not one date. |
| Cloud and terrain shadow | SCL classes 0, 1, 3, 8, 9, 10, 11 are masked on both dates and in every scene of the series. |
| Single-pixel jitter | MMU of 10 contiguous pixels. |
| Open water | Pixels classified as water on both dates are excluded. |
| Hazy or radiometrically odd scenes | A scene is dropped when its darkest valid pixels are brighter than 0.09 in red (2 of 151 scenes). |

### Parameters and how they were chosen

Thresholds were fixed from the 8 development points and physical reasoning **before** the validation points were scored,
and were not changed afterwards. After scoring, the queue was changed from "confirmed sites only" to two tiers; that changes which sites are listed, not any threshold.

| Parameter | Value | Basis |
|---|---|---|
| Spectral angle | ≥ 6° | Unchanged dev points: ≤ 2.7°. Changed dev points: ≥ 8.2°. The uncertain dev point: 4.7°. |
| NDVI on Period 2 | ≤ 0.30 | Dev points with real surface change are ≤ 0.14 on Period 2. |
| Seasonal peak 2022–2023 | ≥ 0.45 | The land carried seasonal vegetation before Period 1. |
| Seasonal peak 2026 | ≤ 0.35 | DEV-04 (earthworks): 0.05. DEV-03 (cropland by sub-metre imagery and the series): 0.83. |
| Loss of seasonal peak | ≥ 0.25 | A real loss of cover, not a marginal one. |
| MMU | 1,000 m² | Challenge default: 10 contiguous 10 m pixels, 8-connected. |
| CRS | EPSG:32642 | All areas are pixel counts × 100 m² on the pack grid. |

## Sample check (26 validation points)

Matching rule as specified: a point is flagged if it lies inside a candidate polygon or within 10 m of one.

| Category | Reference | Queue output | Count | Examples |
|---|---|---|---|---|
| Supported detections | construction change | flagged | **9** | VAL-05 → CHG-0001 (New Tashkent core, tier 1); VAL-01 (quarry, tier 1); VAL-02 (industrial yard, tier 2 `bare_before`) |
| False positives | unchanged | flagged | **1** | VAL-20: within 10 m of a tier-2 `regrew` site |
| Missed changes | construction change | not flagged | **1** | VAL-06: still vegetated on Period 2; grading appears in Nov 2025 |
| Correctly unchanged | unchanged | not flagged | **9** | VAL-11 … VAL-19 |
| Uncertain cases | uncertain | any | **6** | VAL-21 … VAL-26 |

**The tier-1-only view.** Counting only confirmed sites as flagged gives 2 supported, 0 false positives, 8 missed. Seven reference construction points lie in tier 2.
For every reference point we built an evidence sheet ([`docs/audit/`](docs/audit/)): Sentinel-2 on both dates, sub-metre captures before and after
(Esri Wayback, capture dates from tile metadata) and the full NDVI series. These readings are ours, made from imagery, and need an expert's confirmation.

| Points | Tier | Our reading |
|---|---|---|
| VAL-07, VAL-08, VAL-09, VAL-10 | 2, `regrew` | Cropland. Sub-metre captures show fields before and after; the crop cycle continues in 2026 (seasonal peak 0.83–0.91). |
| VAL-04 | 2, `regrew` | Same houses in both captures, no substantial change at 10 m. |
| VAL-03 | 2, `regrew` | Existing highway widened and resurfaced; roadside vegetation remains. A real change if road works on an existing corridor count. |
| VAL-02 | 2, `bare_before` | Industrial yard: plots cleared, larger roofed buildings north of the point. **A real change the vegetation series cannot confirm.** |

Full per-point notes are in [`docs/audit_notes.json`](docs/audit_notes.json) and in the dashboard's Sample check view.

**Limitations of this check.** The reference labels were derived from the same Sentinel-2 pair with Sentinel-1 QA and are marked
`expert_verified = False`, so the table measures agreement with image-based labels, not field truth. 26 points describe the checked sample only;
they are not an area-wide accuracy estimate.

## How exact the outlines are

An outline is the outer edge of the 10 m pixels that passed both rules, so it is exact to about one pixel and steps in
10 m squares. The dashboard smooths it for display over sharp imagery; the exported files keep the exact pixels.
`python3 src/explain_boundary.py` measures two things on this run:

- **Stability.** Moving any single threshold by a clear step (for example the spectral angle from 6° to 5° or 7°) changes the confirmed area by at most 11%, and the overlap with the published sites stays at 0.89 or more ([`outputs/boundary_stability.csv`](outputs/boundary_stability.csv)).
- **Edge pixels.** 837 of the 1,067 confirmed sites are smaller than 0.5 ha, and in them a median of 89% of the pixels lie on the edge; for sites over 10 ha it is 27%. For small sites the location is reliable and the shape and area are approximate.

There are no reference polygons, so no boundary accuracy is claimed. [`docs/boundary_steps.png`](docs/boundary_steps.png) shows how the outline of one site appears, step by step.

## Limits of this version

- **Confirmation only works on land that carried vegetation.** New buildings on land that was already bare or paved in 2023, and road resurfacing, end up in tier 2 and are not confirmed (VAL-02, VAL-03, DEV-02). Sentinel-1 double-bounce is the planned co-sensor for this class; it is not in this version.
- **Tier 2 is large.** 8,072 sites that are mostly farmland stay in the queue by design, below every confirmed site.
- **Onset is the loss of vegetation**, i.e. site clearing, not the first concrete. Sampling is one scene per ten days where clouds allow.
- **Confirmation uses the 2026 season**, after Period 2. In live use the newest alerts would stay `medium` until one season has passed.
- **One site per connected zone.** By the challenge grouping rule the New Tashkent core is a single 465 ha site. Its card advises a desk review first and visits by phase.
- **The 3D scene is an illustration.** Ground and roofs are real sub-metre pixels; footprints come from Segment Anything; building height is an AI estimate of storeys, not a measurement.
- **No approval data.** No real or synthetic approval records are used anywhere.
- **The sharp basemap is dated by archive release**, not by capture. Capture dates are read from tile metadata only for the frames in the site card and the 3D dossier.

## Reproduce

With Docker, `docker compose run --rm argus pipeline` runs step 2 below in one go (step 1 is still needed).
The image pins the exact library versions the committed results were produced with (`constraints.txt`, Python 3.13).

Without Docker, dependencies (Python 3.10+):

```bash
pip install -r requirements.txt
```

1. Download `uzspace_ch2_new_tashkent_pack.zip` from the Challenge 2 Google Drive folder and unpack it to
   `data/uzspace_ch2_new_tashkent_pack/` (or point the `CH2_PACK` environment variable to it). The data pack is not in this repository.
2. Run the pipeline:

```bash
python3 src/fetch_series.py      # Sentinel-2 L2A red/NIR/SCL for the pack grid from Earth Search (AWS Open Data), ~2.3 GB, a few minutes
python3 src/build_cube.py        # stack the scenes on the pack grid, apply the quality gate
python3 src/features.py          # seasonal NDVI peaks per pixel
python3 src/detect.py            # candidate sites, tiers, queue, metrics, sample check -> outputs/   (about 10 s)
python3 src/audit_points.py      # evidence sheets for the 34 reference points -> docs/audit/
python3 src/site_assets.py 60    # series for tier-1 sites, sub-metre frames for the top 60 -> app/data/
python3 src/export_app.py        # dashboard data -> app/data/
python3 src/basemap.py           # sharp basemap of the whole area on five dates -> app/data/base/ (display only)
python3 src/benchmark.py         # classical baselines against the Argus steps -> outputs/benchmark.csv
python3 src/explain_boundary.py  # outline stability and the step-by-step figure -> outputs/, docs/
cd app && python3 -m http.server 8000
```

`src/explore_dev.py` and `src/explore_rules.py` print the development-point values the thresholds are based on.
`src/buildings_sam.py` (optional) outlines structures for the 3D view and needs `torch`, `opencv-python-headless`, `segment-anything` and the ViT-H weights.

## Data and licences

| Source | Dates, resolution | Licence | Use |
|---|---|---|---|
| Copernicus Sentinel-2B L2A, data pack | 2023-08-17 and 2025-08-16, 10 m, 6 bands, tile 42TWL, EPSG:32642; processed via Microsoft Planetary Computer | Copernicus open data policy | Two-date rule |
| Copernicus Sentinel-2 L2A, Earth Search STAC (Element 84), COGs on AWS Open Data | 149 scenes, Jan 2022 – Nov 2026, 10 m red and NIR, SCL at 20 m, same grid | Copernicus open data policy | Confirmation, onset dating |
| OpenStreetMap roads (data pack) | undated | ODbL, © OpenStreetMap contributors | Road-distance term only; OSM buildings are not used |
| Esri World Imagery (Wayback), Maxar and Vantor captures | 0.3–0.5 m, capture dates read from tile metadata | Esri terms of use; not redistributed in this repository | Auditing reference points and the top 60 sites; the display basemap and the 3D dossier. Downloaded to the user's disk by the `frames` job, never used for detection |

Contains modified Copernicus Sentinel data 2022–2026. The pack scene of 2023-08-17 and our copy of it agree to a median NDVI difference of 0.001.
No personal data, no owner information, no approval records.

## AI disclosure

- **Detection, dating, tiers and ranking use no machine-learned model.** They are the transparent rules above and can be reproduced with the commands in "Reproduce".
- **AI readings of the top 60 sites.** A vision-language model (Claude) was shown the before/after sub-metre frames of each of the 60 highest-priority sites and wrote what is visible, the likely activity and what to check on site. Result: 47 described as construction-related (15 buildings, 23 earthworks, 7 roads, 1 paving, 1 quarry), 11 as farmland cleared with no construction visible, 2 as unclear; see `outputs/ai_site_readings.json`. These readings are shown in the dossier with a label, do not change rank or status, and have not been checked by an expert.
- **Suggested next step** in the site card is rule-based (onset recency, size, tier), not generated.
- **3D structures.** `src/buildings_sam.py` outlines roof-like shapes on the newest sub-metre frame with Segment Anything (Meta, ViT-H). Height is not measured: the same vision-language model estimated the typical number of storeys per site from the imagery, and the scene draws 3.2 m per storey.
- **Demo video.** The screen recording is the real dashboard running in Docker, driven scene by scene by `tools/record_demo.js`; nothing is mocked. The English voiceover is synthesised with ElevenLabs from the script in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).
- **Code and documentation.** The code, the visual readings of the evidence sheets, the translations and this README were written with an AI coding assistant (Claude) under the team's direction. The team chose the direction (site history instead of two images, two tiers, the site card, the 3D dossier), reviewed the results and is responsible for them.

## Repository layout

| Path | Content |
|---|---|
| [`src/`](src/) | The method: series download, cube, features, detection, dating, exports, benchmark, point inspection |
| [`outputs/`](outputs/) | The required result files and the extra ones listed above |
| [`app/`](app/) | The dashboard and its data |
| [`docs/`](docs/) | Evidence sheets for the reference points, the briefing for the Q&A, the demo script |
| [`tools/`](tools/) | Scripts that record and assemble the demo video |
| [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml), [`constraints.txt`](constraints.txt) | One image for the dashboard and the pipeline, with pinned library versions |

The demo video file is not in the repository: by the hackathon rules it is played from the team leader's laptop. An online copy is at [https://youtu.be/E6kG3l6IMU0](https://youtu.be/E6kG3l6IMU0).

## Documents for the team

- [`docs/QA_PREP_EN.md`](docs/QA_PREP_EN.md) and [`docs/QA_PREP_RU.md`](docs/QA_PREP_RU.md) (also as PDF): the full briefing for the jury Q&A: project, algorithm step by step, outlines, 3D, models, benchmarks, and a bank of 54 questions with ready English answers.
- [`docs/BOUNDARIES_AND_3D_RU.md`](docs/BOUNDARIES_AND_3D_RU.md) (also as PDF): how the outlines and the 3D scene are built, with the measurements above.
- [`docs/HOW_IT_WORKS_RU.md`](docs/HOW_IT_WORKS_RU.md): how outlines, the 3D dossier, the models and the benchmarks work, in plain Russian.
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): the demo video script, scene by scene, and how to re-make the video.
- [`docs/DEFENSE_QA_EN.md`](docs/DEFENSE_QA_EN.md): short answers to the questions the jury is likely to ask.
- [`docs/DEFENSE_QA_RU.md`](docs/DEFENSE_QA_RU.md): the same in Russian, in more detail.
- [`docs/SUBMISSION_CHECKLIST_RU.md`](docs/SUBMISSION_CHECKLIST_RU.md): what the challenge requires and what is left to do.
