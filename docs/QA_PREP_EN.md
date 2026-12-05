# Argus: full briefing for the jury Q&A

For the person who answers the questions. All numbers and thresholds were checked against the code and
the files in `outputs/`.

**How to use it.** Learn sections 1 and 2 by heart. Read sections 3 to 10 twice, to understand them.
Say section 11 (the question bank) out loud. Keep section 12 open during the live demo.

**The rule for an answer.** One sentence and one number, 15 to 20 seconds. If you do not know, say so
and name how it could be checked. Do not argue: "Good point, that is a known limit, because…".

---

## 1. The project in 30 seconds

> Argus helps construction and cadastral inspectors decide which sites to visit first. It compares two
> Sentinel-2 images, confirms each change with a 149-scene time series, dates it and ranks it. On the
> organisers' 26 validation points it supports 9 of 10 reference changes with one false positive. Every
> site is marked "requires review": imagery shows physical change, not whether work is approved.

**The idea in one sentence.** Two images notice a change but cannot tell a harvested field from a
building site. The time series can: on a field the vegetation comes back every year, on a site it does not.

---

## 2. Numbers to know by heart

| What | Number |
|---|---|
| Pilot area | 527 km², New Tashkent |
| The two images of the task | 17 August 2023 and 16 August 2025, Sentinel-2B L2A, 10 m |
| Time series | 149 Sentinel-2 scenes, January 2022 to November 2026, one per ten days |
| Step 1 (two images only) | 7,551 sites, 10,288 ha, 19.5% of the area |
| The whole queue | 9,139 sites, 10,215 ha |
| Tier 1, confirmed | 1,067 sites, 1,250 ha, 2.4% of the area |
| Tier 2, lower priority | 8,072 sites: 5,253 "green again", 2,819 "bare before" |
| Confidence in tier 1 | 614 high, 259 medium, 194 uncertain |
| Sample check on 26 points, whole queue | 9 supported, 1 false positive, 1 missed, 9 correctly unchanged, 6 uncertain |
| Sample check, tier 1 only | 2 supported, 0 false positives, 8 missed, 10 correct, 6 uncertain |
| Smallest site | 1,000 m² = 10 pixels |
| Speed | detection about 10 s; a point check 4 s; the whole pipeline 4 min 12 s |

---

## 3. Data

| Data | Used for | Source | Licence |
|---|---|---|---|
| Sentinel-2B L2A, two scenes, 6 bands | Step 1: comparing two dates | The organisers' data pack | Copernicus, open |
| Sentinel-2 L2A, 149 scenes (red, near infrared, cloud mask) | Step 2: confirmation and start date | Earth Search catalogue, cloud files on AWS | Copernicus, open |
| Pilot boundary | Area mask | Data pack | — |
| OpenStreetMap roads | Only the distance to a major road in the priority score | Data pack | ODbL |
| 8 development points, 26 validation points | Choosing thresholds; the sample check | Data pack | — |
| Sub-metre imagery, Esri World Imagery (Maxar, Vantor) | Display only: sharp map, before and after, 3D | Esri Wayback archive | Esri terms, not stored in the repository |

What matters:

- **We capture nothing ourselves.** All data is existing and open, except the Esri imagery used for display.
- **OpenStreetMap buildings are not used.** "Not on the map" is never treated as a sign of construction.
- **The data pack is not in the repository**, as the rules require.
- **One grid for everything**: 2359 × 2234 pixels of 10 m, projection EPSG:32642 (UTM zone 42N).
- **Our series matches the pack.** We downloaded the scene of 17 August 2023 ourselves and compared it
  with the pack: the median NDVI difference is 0.001.

---

## 4. The algorithm, step by step

Detection uses no trained model. It is rules with thresholds, and every threshold sits in the `PRM`
dictionary at the top of `src/detect.py`.

### Step 0. Which pixels are considered

A pixel takes part if it is inside the pilot boundary, is not cloud or shadow on either date (by the
satellite's scene classification, classes 0, 1, 3, 8, 9, 10, 11 are excluded) and is not water on both dates.

### Step 1. Two images: did the surface change

A pixel passes if both hold:

- **the spectral angle between the two dates is at least 6°.** The six bands of an image form a vector.
  The angle between the vectors of the two dates shows how much the "colour" of the surface changed.
  It does not depend on brightness, so shadow, haze and illumination barely affect it. Unchanged
  development points are at most 2.7°, changed ones at least 8.2°;
- **NDVI on the second image is at most 0.30**, which means no vegetation in 2025.

NDVI = (near infrared − red) / (near infrared + red). Dense vegetation gives 0.6 to 0.9, bare ground
and asphalt about 0.1.

Result of step 1: 7,551 sites, 19.5% of the area. Most of it is cropland: a field harvested on one date
and green on the other.

### Step 2. The time series: did vegetation return

For each pixel, over 149 dates, we compute the **seasonal peak** of every year: the second-highest NDVI
from March to October (at least 3 observations are required). The second-highest, not the highest, so
that a single outlier cannot decide.

A pixel is **confirmed** if all three hold:

- the peak before the change is at least 0.45 (the larger of 2022 and 2023): the land was green;
- the peak of 2026 is at most 0.35: vegetation did not return;
- the drop of the peak is at least 0.25.

Where the thresholds come from: development point DEV-04 (a real clearing) has a 2026 peak of 0.10;
DEV-03 (cropland, although labelled as construction) has 0.85.

How the series is built (`src/fetch_series.py`, `src/build_cube.py`, `src/features.py`):

- for every ten days the least cloudy scene is taken; scenes with more than 25% cloud over the area are skipped;
- two hazy scenes were dropped by a quality check;
- clouds, shadows and snow are masked pixel by pixel with the scene classification.

### Step 3. Sites and two tiers

Neighbouring pixels that passed are joined into sites: neighbours in 8 directions (a side or a corner).
Sites smaller than 10 pixels (1,000 m²) are dropped. Both rules are set by the challenge.

- **Tier 1, "confirmed"**: passed steps 1 and 2. They go first in the queue.
- **Tier 2, "lower priority"**: passed step 1 only. Split into "green again" (2026 peak above 0.35, most
  likely cropland) and "bare before" (no vegetation even before the first image, so the series can
  confirm nothing).

Tier 2 is not thrown away; it is ranked lower. This is a deliberate choice: see section 8.

### Step 4. The start date

For each confirmed pixel we look for the **change point** in its NDVI series: the moment that best
splits the series into two segments with a different mean level, the later one lower. A segment has at
least 4 observations. Code: `src/dating.py`.

The date of a site is the median of its pixel dates. The spread is shown as the range from the 10th to
the 90th percentile. Accuracy is a few weeks at best, because the series has one scene per ten days. It
dates the clearing of the land, not the first concrete.

### Step 5. Priority

A score from 0 to 1, the sum of four parts:

| Part | Weight | How it is computed |
|---|---:|---|
| Area | 0.35 | logarithmic: 0.1 ha → 0, 100 ha → 1 |
| Recency | 0.30 | 1 if cleared just before the second image; 0 if 24 months earlier or outside the window |
| Loss of green land | 0.20 | how far the peak before the change is above 0.45 |
| Nearness of a road | 0.15 | 1 at a major road, 0 at one kilometre and beyond |

The weights are an expert choice, not the result of training: there is no data to learn weights from.
They can be changed in `PRM` in a minute. Every site in the queue records how its score is composed.

Tier 2 is ranked within itself: first "bare before", then "green again", and inside each group by area
and nearness of a road. Its scores are always below the lowest score of tier 1.

### Confidence and type

- **High**: the clearing began between the two images, and the 2026 peak is at most 0.25.
- **Medium**: the other confirmed sites.
- **Uncertain**: the clearing began more than 60 days before the first image. It should be checked that
  work continued in 2023 to 2025.
- The type "earthworks" is set if the bare soil index on the second image is at least 0.05.

---

## 5. Outlines: how they are drawn

**No neural network draws the outlines.** An outline is the outer edge of the joined pixels of step 3,
turned into a polygon by `rasterio.features.shapes` in `src/detect.py`.

- The true outline **steps in 10 m squares**, because it is the edge of pixels.
- On the sharp map and in 3D the outline is **smoothed for display only** (corner cutting, two passes).
  The files `candidate_sites.gpkg` and `review_queue.geojson` keep the exact pixels.
- In the "Greenness: before / after" view the outline is shown unsmoothed, in steps.
- **Yellow** is every confirmed site, **cyan** is the selected one.
- An outline marks where the surface changed. It is **not a land plot boundary** from the cadastre.
- The largest site, CHG-0001 (465 ha), is the core of New Tashkent. It is one site because, by the
  grouping rule, all its pixels touch. The card advises reviewing it by phase.

---

## 6. The 3D dossier

**An extra visualisation. It takes no part in finding or ranking sites.** 59 of the top 60 sites have one.

| Layer | Source | Fact or estimate |
|---|---|---|
| Ground | An archive sub-metre photo (0.3 to 0.5 m) on the chosen date, up to five dates since 2022 | Fact. The capture date is read from the image metadata |
| Glowing outline | The site of section 5, raised as a "wall" and smoothed | The detection is fact; the shape is smoothed |
| Buildings | The Segment Anything model (ViT-H) outlines objects on the newest photo | Model output, not verified |
| Height | An AI model estimated the number of storeys from the photo; we draw storeys × 3.2 m | **An estimate, not a measurement** |

How buildings are selected (`src/buildings_sam.py`): Segment Anything returns every mask on the photo.
We keep only roof-like ones: 60 to 6,000 m², not narrower than 5 m, not more elongated than 8 to 1,
inside the site outline, not soil-coloured. Nearly rectangular masks become rectangles; the others are
simplified and aligned to their main direction. Total: 63 footprints on 12 sites.

What the 3D does not have: terrain, true roof shapes, measured heights. It is not photogrammetry and
not lidar.

Why many sites show only bare ground: the algorithm catches the clearing of land, which is the start of
work. Of the top 60 sites the AI reading describes 15 as buildings, 23 as earthworks, 7 as roads, one
as paving and one as a quarry, 11 as farmland and 2 as unclear.

---

## 7. What AI does and does not do

| Component | What it does | Affects the result | Status |
|---|---|---|---|
| Rule-based detector | Sites, tiers, date, priority | Yes | Not AI. The same input always gives the same output |
| "What to do" in the site card | The next step for the inspector | No | Not AI: a rule on recency, size and tier |
| Segment Anything (Meta, ViT-H) | Building footprints in 3D | No | Not verified |
| Vision-language model (Claude) | Descriptions of the top 60 sites, storey estimates | No | Labelled "AI reading", not expert-verified |
| ElevenLabs | The voice in the demo video | No | Disclosed in the README |
| AI coding assistant (Claude) | Code, documentation, translations, the demo recording | No | Disclosed in the README |

What the team did: chose the approach (the history of a site instead of two images, two tiers, the
dossier), reviewed the results and is responsible for them.

Why rules and not a neural network: we have 8 development points and 26 validation points. A network
cannot be trained on that, and a pretrained one is a black box that cannot be explained to an
inspector. A rule can be read, checked and changed.

---

## 8. Validation and benchmarks

### How the sample check is computed

The organisers' rule: a point is flagged if it is inside a site or within 10 m of one. Five categories:
supported (reference "construction", flagged), false positive (reference "unchanged", flagged), missed
(reference "construction", not flagged), correctly unchanged, uncertain.

Thresholds were chosen on the 8 development points only. The 26 validation points took no part in tuning.

### Our result

- **The whole queue: 9 / 1 / 1 / 9 / 6.**
- The false positive is VAL-20: the point is within 10 m of a tier-2 "green again" site.
- The missed one is VAL-06: by our reading, the change there happens after the second image.
- **Tier 1 only: 2 / 0 / 8 / 10 / 6.**

### Why tier 1 "misses" 8 points and why we do not hide it

Seven reference "construction" points lie in tier 2. By our reading of sub-metre imagery and the series,
four of them (VAL-07 to VAL-10) are cropland, one shows no visible change, one is a road widening and
one is a real change on land that was already bare. **This is our reading of imagery, not an expert's.**
The organisers' labels are also marked as not expert-verified.

So we do not throw tier 2 away; we rank it lower. The inspector first sees 2.4% of the area with no
false positive, and everything else stays in the queue.

### Comparison with simple methods (identical terms)

| Method | Share of the area | Supported | False positives | Missed |
|---|---:|---:|---:|---:|
| Organisers' example (not re-run) | 21.2% | 7 | 0 | 3 |
| NDVI differencing, threshold 0.15 | 21.2% | 9 | 2 | 1 |
| Change vector magnitude, threshold 0.082 | 48.8% | 10 | 4 | 0 |
| Spectral angle, threshold 6° | 46.0% | 10 | 4 | 0 |
| Argus, step 1 | 19.5% | 9 | 1 | 1 |
| Argus, tier 1 | 2.4% | 2 | 0 | 8 |
| The whole Argus queue | 19.4% | 9 | 1 | 1 |

Identical terms means the same mask, the same grouping and the same matching rule. The thresholds of
the baselines were set by one recipe on the 8 development points.

Honest conclusions:

- The simple methods find everything but flag almost half of the area.
- Our step 1 finds 9 of 10 with one false positive on a fifth of the area.
- By these numbers the whole queue equals step 1. The benefit of the time series, order and dates, is
  not measured by this check.
- **This is a check on 26 points. It must not be called the accuracy of the system over the area.**

---

## 9. The platform

A static page with no server side: the map uses Leaflet, the 3D uses three.js, and both libraries and
the fonts ship with the app. Three languages: English, Russian, Uzbek.

| Tab | What is there |
|---|---|
| Review queue | The working screen: the list, the map, the site card |
| 3D dossier | A separate extra view for 59 sites |
| Benchmarks | The comparison table, AI components, speed; a button to the 26 points on the map |
| How it works | The four steps, how an outline appears, the models, parameters, limits |

**The queue screen.** On the left, rows: a thumbnail, what is there, since which month the ground is
bare, the area. In the centre, the map in two views: "Timelapse" (a sharp map on five dates, with a
film strip) and "Greenness: before / after" (summer 2023 against summer 2026; green is vegetation, sand
is bare ground). Under the map, the chart of the site's greenness by date. On the right, the card: the
verdict, before and after, the AI reading, the next step, the priority, the buttons "Plan a visit" and
"Not construction", and the export of the visit list.

**The sharp map.** Esri imagery on five dates is downloaded once by the `frames` service and stored on
disk, so the map works without the internet. The label under a frame is the release date of the
archive, not the capture date. If the basemap is missing the map takes tiles from the network, and
without the network it shows Sentinel-2.

---

## 10. Reproducibility

- The repository is public: `github.com/arslan15114/Argus_hackathon_MVP`.
- Start: `docker compose up --build`, then `http://localhost:8000`.
- Library versions are pinned in `constraints.txt`.
- Re-running detection in the container matches the committed `review_queue.csv`,
  `summary_metrics.csv` and `validation_results.csv` byte for byte.
- A check of any point: `docker compose run --rm argus inspect LAT LON`, 4 seconds.
- The benchmark: `docker compose run --rm argus benchmark`.
- Re-running the method needs the organisers' data pack in the `data/` folder.

A bug we found and fixed (a good example for "what was hard"): in six scenes a radiometric offset of
+1000 was removed twice, winter NDVI came out too high, and start dates drifted to March 2025. The
decision is now made from the data itself, not from a metadata flag.

---

## 11. Question bank: ready answers

### The six questions from the organisers' training

**"Can you run this live on another date or area right now?"**
> Yes. `docker compose run --rm argus inspect LAT LON` checks any point of the area in four seconds and
> prints which rules fired. The timelapse shows five dates, and re-running detection with a changed
> threshold takes about thirty seconds. A new area needs its own Sentinel-2 download first.

**"How did you count false positives and missed detections?"**
> With the challenge rule: a point is flagged if it is inside a site or within ten metres of one. That
> gives nine supported, one false positive and one missed. The false positive, VAL-20, is next to a
> field that changed. The missed one, VAL-06, changes after the second image.

**"Why this satellite dataset and method over a simpler baseline?"**
> We ran the simpler baselines on identical terms. Spectral angle alone flags 46 percent of the area
> with four false positives. Our first step flags a fifth with one. The time series then gives what two
> images cannot: a confirmed tier of 2.4 percent of the area and a start date for every site.

**"Which parts were AI-assisted, and what did you write?"**
> Detection, dating and ranking are plain rules, no trained model. AI is used for three labelled extras:
> Segment Anything outlines buildings in 3D, a vision-language model describes the top sixty sites, and
> the demo voice is synthesised. The code was written with an AI coding assistant, which the README
> discloses. We chose the approach, reviewed the results and are responsible for them.

**"What breaks your method?"**
> Three things. Building on land that was already bare: there is no vegetation to lose, so it stays in
> the lower tier; the fix is Sentinel-1 radar. Confirmation needs one growing season after the change.
> And sites under one thousand square metres are below the mapping unit.

**"How would an Uzbek agency or planner actually use this?"**
> As a quarterly work list. An inspector opens the queue, sees the confirmed sites first with a start
> date and a suggested next step, plans visits and exports the list for the field team. Their own
> approval register stays the source of truth; Argus only says where to look.

### Method

**"What model draws the site boundaries?"**
> None. A boundary is the outer edge of pixels that passed two rules: the surface changed between the
> two images, and vegetation did not come back in 149 dates. Neighbouring pixels are joined and the edge
> becomes a polygon.

**"Why are the outlines smooth if the pixel is ten metres?"**
> Smoothing is for display only. The exported GeoPackage keeps the exact ten-metre pixels.

**"Isn't this just NDVI thresholding?"**
> NDVI differencing is one of our baselines: it flags more area and gives two false positives. We use
> spectral angle over six bands for the two dates, and then the seasonal behaviour over five years,
> which a single threshold cannot capture.

**"Why spectral angle?"**
> It measures the change in the shape of the spectrum, not its brightness, so haze, shadow and
> illumination affect it much less. Unchanged development points are under 2.7 degrees, changed ones
> above 8.2.

**"Why no deep learning?"**
> We have 8 development points and 26 validation points. That cannot train a network, and a pretrained
> black box could not be explained to an inspector. Every rule here can be read and changed.

**"How were the thresholds chosen?"**
> On the eight development points and physical reasoning only. The 26 validation points were never used
> for tuning. All thresholds sit in one dictionary at the top of `src/detect.py`.

**"How do you date the start?"**
> For each pixel we find the change point that best splits its NDVI series into a higher and a lower
> segment. The site date is the median over its pixels, with the 10th to 90th percentile as the range.
> It dates the clearing of vegetation, not the first concrete.

**"How accurate is the date?"**
> A few weeks at best: the series has one scene per ten days. We have no ground truth for dates, so we
> report a range, not an accuracy.

**"How does the ranking work? Why these weights?"**
> Four parts: area 0.35, recency 0.30, loss of green land 0.20, distance to a major road 0.15. The
> weights are an expert choice, not learned, because there is nothing to learn them from. Each site
> shows how its score is composed, and the weights can be changed in one place.

**"You use images from 2026. The task is 2023 to 2025."**
> The two-date comparison of the task is our first step, unchanged. The extra open Sentinel-2 scenes
> confirm it. The cost is honest: a change needs one growing season to be confirmed, and until then it
> sits in the lower tier.

**"So you cannot detect in real time?"**
> Step one works as soon as the second image exists. Confirmation takes one season. Both tiers are in
> the queue, so nothing waits to be shown.

**"What about clouds?"**
> We take the least cloudy scene of every ten days, mask clouds and shadows per pixel with the scene
> classification, and use the second-highest seasonal value, so one bad observation cannot decide.

**"Site one is 465 hectares. Is that one site?"**
> By the grouping rule, yes: all its pixels touch. It is the New Tashkent core. The card advises a desk
> review first and visits by phase.

**"Why a minimum of one thousand square metres and eight-connectivity?"**
> Both are the challenge defaults.

### Validation

**"What is your accuracy?"**
> Nine of ten reference changes supported with one false positive on the organisers' sample. That is a
> check on 26 points, not area-wide accuracy, and we do not claim one.

**"Your confirmed tier finds only two of ten."**
> Correct, and we show that number. Seven reference changes sit in the lower tier. By our reading of
> sub-metre imagery four of them are cropland, but that reading is ours, not an expert's. So we do not
> drop that tier: it stays in the queue, ranked below.

**"How do you know the reference points are wrong?"**
> We do not claim they are wrong. We looked at sub-metre captures and the full series for each point
> and wrote down what we see. Neither the reference labels nor our reading is expert-verified.

**"Did you tune on the validation points?"**
> No. Thresholds were fixed on the eight development points. The validation points were used once, for
> reporting.

**"The full queue has the same numbers as step one. What does the time series add?"**
> Order and dates. This check counts whether a point is flagged, not where it stands in the queue. The
> series puts 2.4 percent of the area first, with no false positive there, and gives every site a start
> date.

### Benchmarks

What to understand. We compared six approaches on identical terms: the same pixel mask, the same
grouping into sites, the same matching rule on the 26 points. Only the rule "this pixel changed" differs.
The script is `src/benchmark.py`, the result is in `outputs/benchmark.csv` and on the "Benchmarks" page.

The baselines:

- **NDVI differencing**: greenness dropped by more than a threshold. A classic, but blind to building on bare land.
- **Change vector magnitude**: how strongly all six bands changed. It reacts to brightness too, so it fires on almost everything.
- **Spectral angle**: how much the "colour" of the surface changed. It is one half of our step 1.

The threshold of each baseline was set by one recipe on the 8 development points: the midpoint between
the highest unchanged point and the lowest changed point above it. That gives an NDVI drop of at least
0.15, a magnitude of at least 0.082 and an angle of at least 6°.

**"What baselines did you compare against?"**
> Three classical two-date methods: NDVI differencing, change vector magnitude and spectral angle. Plus
> the organisers' own example baseline, quoted from the pitch training and not re-run by us.

**"Is the comparison fair?"**
> Every method runs on the same pixels, the same grouping into sites and the same matching rule. Only the
> pixel rule differs. Baseline thresholds come from the eight development points by one fixed recipe:
> the midpoint between the highest unchanged point and the lowest changed point above it.

**"Why do spectral angle and change magnitude flag half of the area?"**
> Because between two August images most farmland changes its spectrum: one field is harvested, another
> is green. They find all ten reference changes, but also four of ten unchanged points and 46 to 49
> percent of the area. Nobody can review that.

**"Why is your step one better than NDVI differencing?"**
> On this sample it flags less area, 19.5 against 21.2 percent, with one false positive instead of two.
> It also does not depend on vegetation being there before, because it asks for a change of spectrum
> and bare ground now.

**"The organisers' baseline has zero false positives. Yours has one."**
> Yes. Theirs misses three reference changes, ours misses one. On ten positives that is a trade of one
> false positive for two more detections. With this few points neither is clearly better, and we say so.

**"What is your precision and recall?"**
> On the sample, nine of ten flagged reference points are changes and nine of ten changes are flagged.
> We do not publish these as accuracy: with ten points per class the 95 percent interval for nine of
> ten runs from about 60 to 98 percent.

**"Is 26 points statistically meaningful?"**
> No, and the page says so. One point moves a rate by ten percentage points. It is a sanity check that
> the organisers defined, not an accuracy estimate.

**"What does the share of the area tell us?"**
> How much an inspector would have to look at. A method that flags half of the district finds
> everything and helps nobody. The confirmed tier is 2.4 percent of the area.

**"The full queue equals step one in this table. So the time series changes nothing?"**
> In this table, yes, because it counts whether a point is flagged, not where it stands in the queue.
> The series decides the order: 1,067 sites with no false positive on the sample go first, each with a
> start date. A ranking measure would need more reference points than we have.

**"Why did you not benchmark against a deep learning model?"**
> There is no labelled training set for this area, and a pretrained model would need its own validation,
> which 26 points cannot give. We compared against methods that can be run and checked in seconds.

**"How did you benchmark the AI components?"**
> We did not, and we say so. There is no ground truth for building footprints or for the site
> descriptions here. They are labelled as unverified and kept out of detection and ranking.

**"Can you re-run the benchmark now?"**
> Yes: `docker compose run --rm argus benchmark`. It takes a few seconds and stops with an error if its
> Argus row disagrees with the submitted metrics.

**"What would a proper validation look like?"**
> Expert labels or field visits for a stratified sample of a few hundred sites from both tiers, and then
> precision among the top-ranked sites. That is the second month of the pilot we propose.

**"How fast is it?"**
> Detection and the queue take about ten seconds on a four-core machine without a GPU. A point check
> takes four seconds. The whole pipeline takes about four minutes once the scenes are downloaded.

### 3D and AI

**"Is the 3D real?"**
> The ground and the outline are: a real archive photo and our detection. Buildings are outlined by
> Segment Anything, and heights are an AI estimate of storeys, not a measurement. It takes no part in
> detection or ranking.

**"How are building heights obtained?"**
> A vision-language model estimated the number of storeys from the photo, and we draw 3.2 metres per
> storey. It is labelled as an estimate everywhere.

**"Which AI model wrote the site descriptions?"**
> Claude, a vision-language model. It saw the before and after frames of the sixty highest-priority
> sites. The text is labelled as an AI reading and does not change rank or status.

**"Is the suggested next step generated by AI?"**
> No. It is a rule on how recent and how large the change is.

**"Can the AI be wrong?"**
> Yes, which is why it is labelled, kept out of the ranking, and the card says to verify on site.

### Data and law

**"Can you tell legal from illegal construction?"**
> No, and we never say so. Imagery shows physical change. Whether work is approved is answered by the
> approval register, which the inspector checks. Every site is marked "requires review".

**"Do you use owner or personal data?"**
> No. Only imagery and open road data.

**"Is the sub-metre imagery yours?"**
> No. It is the Esri World Imagery archive, used for display only and not redistributed in the
> repository. In production the operator's own high-resolution imagery would take its place.

**"Do you use OpenStreetMap buildings?"**
> No. Only major roads, for one term of the priority score. A building missing from the map is never
> treated as evidence.

**"Why Sentinel-2 at ten metres and not higher resolution?"**
> It is free, covers the whole area every few days, and has five years of history. Ten metres is enough
> to find a site of a thousand square metres; sub-metre imagery is then used to look at it.

### Product and next steps

**"Who is the user?"**
> Construction and cadastral inspectors of Tashkent and the two districts of the pilot area.

**"What is new compared to existing tools?"**
> The history behind each site. Most change maps give a polygon. We give a ranked site with a start
> date, a written reason for its priority, and the reason why other changes are ranked lower.

**"What would you do next?"**
> Add Sentinel-1 radar to confirm building on bare land, review the top fifty sites together with city
> inspectors, and move to quarterly runs with a field mode that records the visit.

**"How does it scale to the whole country?"**
> The data is free and the processing is light: the full pipeline for 527 square kilometres takes about
> four minutes on four cores once the scenes are downloaded. It scales with area.

**"What was the hardest bug?"**
> In six scenes a radiometric offset was removed twice. Winter vegetation looked too high and start
> dates drifted to March 2025. We now decide from the data itself, not from a metadata flag.

---

## 12. Cheat sheet for the live demo

| They ask to see | What to click |
|---|---|
| "Show a site" | Review queue → row 2 (CHG-0002, buildings) |
| "How did the place change" | "Timelapse" → the play button under the map |
| "Where is the evidence" | The chart under the map; then "Greenness: before / after" and move the divider |
| "What does the inspector do" | The card on the right → "Plan a visit" → "Export visit list" |
| "Show the 3D" | The "3D dossier" tab → CHG-0002 → "Play" |
| "Show the metrics" | The "Benchmarks" tab |
| "Show the validation points" | "Benchmarks" → "Open the 26 points on the map" → VAL-08 |
| "How does it work" | The "How it works" tab → "How a site outline appears" |
| "Run it on another point" | Terminal: `docker compose run --rm argus inspect 41.2907 69.4843` |
| "Show the thresholds in the code" | `src/detect.py`, the `PRM` dictionary at the top of the file |

The best sites to show: CHG-0002 (apartment blocks, 11 buildings), CHG-0005, CHG-0007.
Site CHG-0001 (465 ha) does not open in 3D: it is larger than the stored frame.

---

## 13. What not to say

- **The words "illegal" and "unpermitted" about a site.** Only "change", "site", "requires review".
- **"90% accuracy".** Only "9 of 10 on the organisers' sample".
- **"A neural network finds the construction".** Detection is rule-based.
- **"We measure building heights".** It is an estimate.
- **"We identify the owner or the permit".** We have no such data.
- **"The reference labels are wrong".** Only "by our reading of imagery, which is not an expert's".
- **"It works in real time"** about confirmation. Confirmation needs one season.

---

## 14. Glossary

| Term | Meaning |
|---|---|
| Sentinel-2 | European satellites with open imagery, 10 m per pixel, a pass every few days |
| L2A | Processing level: the atmospheric correction is already applied |
| NDVI | Vegetation index from −1 to 1 |
| Spectral angle | The angle between the spectra of two dates; a measure of how the surface "colour" changed |
| SCL | The satellite's scene classification: cloud, shadow, water, snow |
| MMU | Minimum mapping unit, here 1,000 m² |
| Tier | Level of the queue: 1 is confirmed, 2 is lower priority |
| Onset | The start date, when vegetation was lost |
| Seasonal peak | The greenness peak of a year |
| Change point | The point where a series changes level |
| Segment Anything | An image segmentation model by Meta; here only for buildings in 3D |
| EPSG:32642 | The map projection: UTM zone 42 north |
| Docker | A way to start the whole platform with one command |

**Careful with the abbreviation SAM.** In remote sensing it means the spectral angle (Spectral Angle
Mapper); in machine learning it means the Segment Anything Model. Say both in full: "spectral angle"
and "Segment Anything".

---

## 15. Format of the defence

- **Stage 1:** a 3-minute video from the team leader's laptop, then 2 minutes of questions. Meanwhile
  the experts look at GitHub, the README and the code. The pass mark is 5 of 10 for a working solution.
- **Final:** 5 minutes including the same video, then 2 minutes of questions with a mandatory live demo.
- **Criteria:** working solution and demo 30%, data and methods 20%, validation 20%, reproducibility
  15%, independent technical contribution 15%.
- **Jury:** Konstantin Kan and Abrorbek Saidov (Uzcosmos), Karlis Skuja (HackTribe); mentor Matīss
  Reinšmits (asya.ai).
