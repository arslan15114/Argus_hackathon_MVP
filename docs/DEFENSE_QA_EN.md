# Argus: answers for the jury Q&A

Two minutes, so each answer is one sentence plus one number. Say it, then stop.
Numbers come from `outputs/summary_metrics.csv`; check them again if the pipeline was re-run.

## One-sentence pitch

Argus helps municipal construction and cadastral inspectors decide which sites to visit first, using a two-date Sentinel-2 change rule
confirmed by a 149-scene Sentinel-2 time series, checked on 26 held-out reference points.

## Numbers to know

| | |
|---|---|
| Pilot area | 527 km², New Tashkent |
| Two images | 17 Aug 2023 and 16 Aug 2025, Sentinel-2B, 10 m |
| Time series | 149 cloud-free scenes, Jan 2022 to Nov 2026 |
| Queue | 9,139 sites, 10,215 ha |
| Tier 1, confirmed | 1,067 sites, 1,250 ha |
| Tier 2, lower priority | 2,819 bare before + 5,253 regrew |
| Sample check, 26 points | 9 supported, 1 false positive, 1 missed, 9 correctly unchanged, 6 uncertain |
| Tier 1 only | 2 supported, 0 false positives, 8 missed |
| MMU | 1,000 m², 10 contiguous pixels |
| Run time | about 10 s once the series is downloaded |

## The six questions from the pitch training

**"Can you run this live on another date or area right now?"**
Yes. `docker compose run --rm argus inspect LAT LON` (or `python3 src/inspect_point.py LAT LON`) checks any point in the area in 4 seconds and shows its full series; in the dashboard, Seasons mode shows any year from 2022 to 2026. Changing a threshold and re-running detection (`docker compose run --rm argus detect`) takes about 30 seconds including the dashboard export.

**"How did you count false positives and missed detections?"**
With the challenge rule: a point is flagged if it is inside a site polygon or within 10 m of one. That gives 9 supported, 1 false positive (VAL-20, next to a field that changed), 1 missed (VAL-06, which changes after the second image).

**"Why this dataset and method over a simpler baseline?"**
The simple baseline is our step 1, a two-date spectral rule. Alone it flags 19.5% of the area and ranks by polygon size; the 149-scene series tells us which changes never regrew, so 1,067 sites go first with a start date.

**"Which parts were AI-assisted, and what did you write?"**
Detection, dating and ranking are plain thresholds with no trained model. AI is used for three labelled extras: Segment Anything outlines structures for the 3D view, a vision-language model describes the before/after frames of the top 60 sites and estimates storeys, and the code and README were written with an AI coding assistant, which is disclosed in the README.

**"What breaks your method?"**
Building on land that was already bare: the vegetation series has nothing to confirm, so those sites stay in tier 2 (VAL-02 is the example). The fix is Sentinel-1 radar. Clouds are handled by the SCL mask and by using 149 dates instead of one.

**"How would an Uzbek agency or planner actually use this?"**
An inspector opens the queue, starts with site 1, sees when work began and what the sub-metre frames show, marks "Plan a visit", and exports the visit list as CSV. Every site says `requires_review`; the permit check stays with the officer.

## Method

**Why spectral angle instead of an NDVI difference?**
It reacts to a change of surface type and ignores overall brightness, so soil moisture and illumination matter less.

**Why 6 degrees?**
Unchanged development points are at most 2.7°, changed ones at least 8.2°.

**How do you tell a field from a construction site?**
A field is green again next season. We take each season's peak NDVI: confirmed means at least 0.45 before, at most 0.35 in 2026.

**Where do those two thresholds come from?**
Two development points: the earthworks point DEV-04 has a 2026 peak of 0.05, the cropland point DEV-03 has 0.83.

**You use 2026, after the second image. Is that allowed?**
We disclose it. The challenge permits extra open data for confirmation; in live use the newest alerts would stay at medium confidence until one season has passed.

**Do you delete the changes that are not confirmed?**
No. They stay in the queue as tier 2 with the reason written in `priority_reason`: "regrew" or "bare before".

**How is the start date found?**
A change point on each pixel's NDVI series: the split that best separates "before" from "after". The site date is the median over its pixels.

**What does the date mean?**
When vegetation was removed for good, so site clearing, not the first concrete.

**How is priority computed?**
0.35 area + 0.30 recency + 0.20 green land lost + 0.15 road distance, each scaled 0 to 1. The dossier shows the sum for every site.

**Why those weights?**
They are a judgement, not a fitted model: large and recent changes matter most to an inspector. They sit in `PRM` at the top of `src/detect.py`.

**Why is one site 465 hectares?**
The New Tashkent core is one connected zone, and the challenge rule makes a connected zone one site. The start-date colours show its phases.

## Validation

**Seven reference construction points are in your lower tier. Why?**
The series does not confirm them. By our reading of sub-metre imagery, four are cropland that is green again in 2026 (VAL-07 to VAL-10), one shows no visible change (VAL-04), one is road widening (VAL-03), and one is a real change on already-developed land (VAL-02).

**Is that reading expert-verified?**
No. It is our reading of imagery and it says so in the README. The reference labels are also marked `expert_verified = False`.

**Did you tune on the validation points?**
No threshold changed after scoring. One thing did change: the queue went from confirmed-only to two tiers, which changes what is listed, not any threshold. The README says this.

**Does 9 of 10 mean 90% accuracy?**
No. It describes 26 checked points, not the whole area.

## Data

**Do you capture imagery yourselves?**
No. We use open Copernicus Sentinel-2 data: the two scenes in the data pack and 149 scenes from Earth Search on AWS.

**How do you know your scenes match the pack?**
The 17 Aug 2023 scene is in both; median NDVI difference 0.001.

**Where do the sub-metre images come from?**
Esri World Imagery Wayback, Maxar and Vantor captures, used only to audit points and the top 60 sites. Capture dates come from tile metadata. They are not redistributed in the repository.

**Do you use OSM buildings?**
No. Only OSM roads, for the road-distance term.

## 3D and the 4D dossier

**What is the 4D dossier?**
For the top 60 sites: every sub-metre capture since 2022 as a 3D scene you can step through in time, with the site boundary raised and structure footprints outlined.

**Is the 3D real?**
Ground and roofs are real sub-metre pixels. Footprints come from Segment Anything. Height is an AI estimate of storeys, not a measurement, and the scene says so.

**Does the AI change detection or rank?**
No. It only describes and illustrates, and it is labelled everywhere.

## Code

**Where are the thresholds?**
`PRM` at the top of `src/detect.py`.

**What does each script do?**
`fetch_series.py` downloads the series, `build_cube.py` stacks it, `features.py` computes seasonal peaks, `detect.py` produces sites, tiers, the queue and the sample check, `dating.py` holds the change-point function, `export_app.py` prepares the dashboard.

**How do I run it?**
`docker compose up --build`, then open `http://localhost:8000`. One image holds the dashboard and the pipeline, with library versions pinned in `constraints.txt`. Re-running detection in the container reproduces the committed queue, metrics and sample check byte for byte.

**What is the dashboard built with?**
A static page: Leaflet for the map, three.js for 3D, both vendored, so it runs offline.

**Did you find and fix a bug?**
Yes. In six scenes the +1000 radiometric offset was removed twice, which inflated winter NDVI and pushed start dates toward March 2025. The decision is now made from the data, not from a metadata flag.

## Legal framing

Every site is `requires_review`. Imagery shows physical change; it does not show whether work is approved. No approval records, no owner data.

## If a question catches a limit

"Good catch, that is a known limit because …" then name the limit from the README and the fix (usually Sentinel-1).
