# Argus · Construction Change Review Queue

UZSpace Hackathon, Challenge 2: monitoring potentially unpermitted construction.
Pilot area: eastern perimeter of Tashkent ("New Tashkent"), 527 km², Sentinel-2 on **2023-08-17** vs **2025-08-16**.

Two images can say that a surface changed. They cannot say whether a field was harvested or a site was cleared.
Argus, the hundred-eyed watchman, never closed all his eyes at once: this project looks at every pixel through
**149 cloud-free Sentinel-2 observations** (2022–2026), keeps only the changes where vegetation never came back,
dates when each one started, and ranks them for an officer.

Every alert has `status = requires_review`. Imagery shows physical change only; nothing here says whether work is approved.

| | |
|---|---|
| Two-date changes after MMU (step 1 alone) | 7,551 sites, 10,288 ha (19.5% of the area) |
| **Candidate sites after time-series confirmation** | **1,067 sites, 1,249.6 ha (2.4%)** |
| Sample check, 26 validation points | 2 supported · 0 false positives · 8 missed · 10 correctly unchanged · 6 uncertain |
| Our reading of the 8 "missed" points | 4 cropland, 1 change after Period 2, 1 no visible change, 2 real misses (see below) |

## Outputs

All files are in [`outputs/`](outputs/):

| File | Content |
|---|---|
| `summary_metrics.csv` | Site count, total area (m², ha), the five diagnostic counts |
| `review_queue.csv` | All 1,067 post-MMU sites: template columns plus `change_type`, `confidence`, `sensors_used`, onset dates and the evidence numbers |
| `candidate_sites.gpkg` | All 1,067 site polygons, EPSG:32642, same `site_id` |
| `validation_results.csv` | One row per validation point: `point_id`, `suggested_label`, `model_output`, `category`, plus matched site and a rule trace |
| `review_queue.geojson` | The same queue with polygons in EPSG:4326 |
| `run_info.json` | Funnel counts and the parameters of this run |

`outputs/ai_site_readings.json` holds the AI readings of the top 60 sites (see "AI disclosure").

### Dashboard

A static page in [`app/`](app/), no server-side code:

- **Map.** The two dates with a compare divider, and a *Seasons* mode that shows each year at its greenest (2022–2026): fields stay green, cleared sites stop.
- **Timeline.** Under the map: the NDVI series of the selected site, the seasonal peaks the rule uses, both image dates and the dated onset. Selecting a year shows that season on the map.
- **Queue.** Every site with a five-bar glyph of its yearly peaks, filters, keyboard stepping (`J`/`K`).
- **Dossier.** A one-sentence verdict, a suggested next step (rule-based), an AI reading of the sub-metre frames (top 60), before/after imagery with capture dates, the score composition and the record.
- **Site in 3D (the 4D dossier).** For the top 60 sites: every sub-metre capture since 2022 (usually five dates) as the ground of a 3D scene that can be stepped through or played in time, the surroundings dimmed, the site boundary raised as a lit outline, the start-date colours as an optional overlay, and structure footprints raised where they were outlined.
- **Three languages.** English, Russian and Uzbek (switch in the top bar; the Uzbek text was machine-translated and should be checked by a native speaker).
- **Triage.** *Plan a visit* / *Not construction* with a note, kept in the browser; *Export visit list* writes a CSV for the field team. The exported `status` is always `requires_review`.
- **Sample check.** All 34 reference points with their evidence sheets and our reading of each.

## Method

1. **Two-date rule (data pack rasters).** Spectral angle between the six-band spectra of the two dates ≥ 6° and NDVI on Period 2 ≤ 0.30.
   The spectral angle reacts to a change of surface type and ignores overall brightness, so illumination and soil-moisture differences matter less.
2. **Time-series confirmation.** For each growing season (March–October) the seasonal NDVI peak is the second-largest cloud-free value.
   A pixel is confirmed when the peak of 2022–2023 is ≥ 0.45 (the land carried vegetation), the peak of 2026 is ≤ 0.35
   (vegetation did not return) and the loss is ≥ 0.25. Harvested, ploughed and fallow fields turn green again and drop out here.
3. **Sites.** Confirmed pixels are grouped 8-connected into polygons; polygons under the MMU are removed. No buffer merge, no splitting.
4. **Onset dating.** A two-segment mean-shift model on each pixel's NDVI series gives the date when vegetation dropped for good.
   The site onset is the median over its pixels; the 10–90% range is reported as `onset_from` / `onset_to`.
5. **Priority.** `score = 0.35·area + 0.30·recency + 0.20·green_loss + 0.15·road`, each term scaled to 0–1:
   area on a log scale (0.1 ha → 0, 100 ha → 1); recency of the onset inside the window (works that started close to Period 2 are the ones
   an officer can still meet at an early stage); the seasonal peak before the change (loss of productive cropland or green cover);
   distance to the nearest OSM trunk, primary, secondary or tertiary road (0 m → 1, 1 km → 0).
   `priority_reason` is generated per site from these numbers for all sites.

`confidence`: **high** when the onset is inside the window and the 2026 peak is ≤ 0.25; **uncertain** when vegetation loss began more than
60 days before Period 1 (the surface kept changing between the two dates, but the start is older); **medium** otherwise.
`change_type`: `earthworks` when the Bare Soil Index on Period 2 is ≥ 0.05, else `other`. We do not claim to separate buildings from paving at 10 m.

### How false positives are handled

| Source | What happens |
|---|---|
| Crop harvesting, ploughing, fallow, crop rotation | Pass the two-date rule, fail the confirmation: the seasonal peak returns the next season. This removes 6,484 of 7,551 two-date sites. |
| Phenological drying, soil moisture, illumination | The spectral angle ignores brightness; seasonal peaks use the whole season, not one date. |
| Cloud and terrain shadow | SCL classes 0, 1, 3, 8, 9, 10, 11 are masked on both dates and in every scene of the series. |
| Single-pixel jitter | MMU of 10 contiguous pixels. |
| Open water | Pixels classified as water on both dates are excluded. |
| Hazy or radiometrically odd scenes | A scene is dropped when its darkest valid pixels are brighter than 0.09 in red (2 of 151 scenes). |

### Parameters and how they were chosen

Thresholds were fixed from the 8 development points and physical reasoning **before** the validation points were scored,
and were not changed afterwards.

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
| Supported detections | construction change | flagged | **2** | VAL-05 → CHG-0001 (New Tashkent core); VAL-01 (quarry spreading over a field) |
| False positives | unchanged | flagged | **0** | none |
| Missed changes | construction change | not flagged | **8** | VAL-02, 03, 04, 06, 07, 08, 09, 10 (read on) |
| Correctly unchanged | unchanged | not flagged | **10** | VAL-11 … VAL-20 |
| Uncertain cases | uncertain | any | **6** | VAL-21 … VAL-26, none flagged |

**What the 8 missed points look like.** For every reference point we built an evidence sheet ([`docs/audit/`](docs/audit/)):
Sentinel-2 on both dates, sub-metre captures before and after (Esri Wayback, capture dates from tile metadata) and the full NDVI series.
These readings are ours, made from imagery, and need an expert's confirmation.

| Points | Our reading | Why not flagged |
|---|---|---|
| VAL-07, VAL-08, VAL-09, VAL-10 | Cropland. Sub-metre captures show fields before and after; the crop cycle continues in 2026 (seasonal peak 0.83–0.91). | Regrowth: this is the false-positive class the rule is built to remove. |
| VAL-06 | Still vegetated on Period 2 (NDVI 0.47); grading appears in the Nov 2025 capture. | The change starts after the comparison window. |
| VAL-04 | Same houses in both captures, no substantial change at 10 m. | Nothing to confirm. |
| VAL-02 | Industrial yard: plots cleared, larger roofed buildings north of the point. | **Real miss.** The land was already developed; nearby trees keep the seasonal peak high. |
| VAL-03 | Existing highway widened and resurfaced. | **Real miss** if road works on an existing corridor count as supported change. |

Full per-point notes are in [`docs/audit_notes.json`](docs/audit_notes.json) and in the dashboard's Sample check tab.

**Limitations of this check.** The reference labels were derived from the same Sentinel-2 pair with Sentinel-1 QA and are marked
`expert_verified = False`, so the table measures agreement with image-based labels, not field truth. 26 points describe the checked sample only;
they are not an area-wide accuracy estimate. For comparison, step 1 alone (no time-series confirmation) flags 8 of the 10 reference
construction points, and with them 10,288 ha of mostly cropland.

## Limits of this version

- **Only vegetated land that turns bare or built.** New buildings on land that was already bare or paved in 2023, and road resurfacing, are not detected (VAL-02, VAL-03, DEV-02). Sentinel-1 double-bounce is the planned co-sensor for this class; it is not in this version.
- **Onset is the loss of vegetation**, i.e. site clearing, not the first concrete. Sampling is one scene per ten days where clouds allow.
- **Confirmation uses the 2026 season**, after Period 2. In live use the newest alerts would stay `medium` until one season has passed.
- **One site per connected zone.** By the challenge grouping rule the New Tashkent core is a single 465 ha site. The onset map in the dashboard shows its phases.
- **No approval data.** No real or synthetic approval records are used anywhere.

## Reproduce

```bash
pip install numpy scipy pandas rasterio shapely pyproj geopandas pyogrio pillow matplotlib requests
```

1. Download `uzspace_ch2_new_tashkent_pack.zip` from the Challenge 2 Google Drive folder and unpack it to
   `data/uzspace_ch2_new_tashkent_pack/` (or point `CH2_PACK` to it). The data pack is not in this repository.
2. Run:

```bash
python3 src/fetch_series.py      # Sentinel-2 L2A red/NIR/SCL for the pack grid from Earth Search (AWS Open Data), ~2.3 GB, a few minutes
python3 src/build_cube.py        # stack the scenes on the pack grid, apply the quality gate
python3 src/features.py          # seasonal NDVI peaks per pixel
python3 src/detect.py            # candidate sites, queue, metrics, sample check -> outputs/
python3 src/audit_points.py      # evidence sheets for the 34 reference points -> docs/audit/
python3 src/site_assets.py 60    # series for all sites, sub-metre frames for the top 60 -> app/data/
python3 src/export_app.py        # dashboard data -> app/data/
cd app && python3 -m http.server 8000
```

`src/explore_dev.py` and `src/explore_rules.py` print the development-point values the thresholds are based on.
`detect.py` runs in about 6 seconds once the cube exists.

## Data and licences

- **Copernicus Sentinel-2 L2A.** Contains modified Copernicus Sentinel data 2022–2026. Data pack: processed via Microsoft Planetary Computer. Time series: Earth Search STAC (Element 84), COGs on AWS Open Data, tile 42TWL, same 10 m EPSG:32642 grid as the pack. The pack scene of 2023-08-17 and our copy of it agree to a median NDVI difference of 0.001.
- **OpenStreetMap roads** (data pack): © OpenStreetMap contributors, ODbL. Used for the road-distance term only. OSM buildings are not used.
- **Esri World Imagery (Wayback)**, Maxar and Vantor captures: used only to audit points and top sites. Capture dates are read from tile metadata, not release dates.
- No personal data, no owner information, no approval records.

## AI disclosure

- **Detection, dating and ranking use no machine-learned model.** They are the transparent rules above and can be reproduced with the commands in "Reproduce".
- **AI readings of the top 60 sites.** A vision-language model (Claude) was shown the before/after sub-metre frames of each of the 60 highest-priority sites and wrote what is visible, the likely activity and what to check on site. Result: 47 described as construction-related (15 buildings, 23 earthworks, 7 roads, 1 paving, 1 quarry), 11 as farmland cleared with no construction visible, 2 as unclear; see `outputs/ai_site_readings.json`. These readings are shown in the dossier with a label, do not change rank or status, and have not been checked by an expert.
- **Suggested next step** in the dossier is rule-based (onset recency, size, confidence), not generated.
- **Optional 3D structures.** `src/buildings_sam.py` outlines roof-like shapes on the newer sub-metre frame with Segment Anything for the 3D view (sites that the AI reading describes as buildings). Height is not measured: a vision-language model estimated the typical number of storeys per site from the imagery, and the scene draws 3.2 m per storey (foundations and slabs are drawn 1 m high). Some footprints are slabs or pads rather than buildings.
- The code, the visual readings of the evidence sheets and this README were produced with an AI coding assistant (Claude).

## Documents for the team (in Russian)

- [`docs/DEFENSE_QA_RU.md`](docs/DEFENSE_QA_RU.md): questions the jury may ask, with answers.
- [`docs/SUBMISSION_CHECKLIST_RU.md`](docs/SUBMISSION_CHECKLIST_RU.md): what the challenge requires and what is left to do.

## Team

Argus · [team members]
