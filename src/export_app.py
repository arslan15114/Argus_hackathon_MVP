"""Export everything the dashboard needs into app/data/ (static files, no server-side code).

The map works in pixel space of the pack grid (Leaflet CRS.Simple): x = (E - xmin) / 10, y = (N - ymin) / 10.
"""
import os, sys, json, shutil, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, geopandas as gpd
from PIL import Image
from common import ROOT, PACK, OUT, WORK, P1, P2, load_stack

APP = os.path.join(ROOT, "app", "data"); os.makedirs(APP, exist_ok=True)
b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816")
T = prof["transform"]; H, W = prof["height"], prof["width"]
XMIN, YMAX = T.c, T.f; YMIN = YMAX - H * 10

def truecolor(b):
    a = np.dstack([b[k] for k in ("red", "green", "blue")])
    a = np.clip(np.nan_to_num(a) / 0.28, 0, 1) ** 0.78
    return Image.fromarray((a * 255).astype("uint8"))

truecolor(b1).save(os.path.join(APP, "s2_p1.jpg"), quality=88)
truecolor(b2).save(os.path.join(APP, "s2_p2.jpg"), quality=88)

# ---- raster overlays
z = np.load(os.path.join(WORK, "detect.npz")); lab, lab2, od, two = z["lab"], z["lab2"], z["onset_day"], z["two_date"]
meta = json.load(open(os.path.join(WORK, "dates.json"))); d0 = dt.date.fromisoformat(meta[0]["date"])
p1, p2 = (dt.date.fromisoformat(P1) - d0).days, (dt.date.fromisoformat(P2) - d0).days
site = lab > 0
t = np.clip((np.nan_to_num(od, nan=p1) - p1) / (p2 - p1), 0, 1)
rgba = np.zeros((H, W, 4), "uint8")
# onset ramp inside the comparison window, oldest to newest: violet -> magenta -> coral -> amber -> pale yellow.
# These hues do not occur in the landscape, and the newest changes are the brightest. Grey-blue = loss began before Period 1.
RAMP = np.array([[0.0, 94, 43, 138], [0.25, 185, 58, 124], [0.5, 242, 101, 79], [0.75, 253, 178, 74], [1.0, 251, 243, 163]], "float32")
for k in range(3): rgba[..., k] = np.interp(t, RAMP[:, 0], RAMP[:, k + 1]).astype("uint8")
early = np.nan_to_num(od, nan=p1) < p1 - 60
rgba[early, :3] = (154, 169, 181)
rgba[..., 3] = np.where(site, 225, 0)
Image.fromarray(rgba).save(os.path.join(APP, "onset.png"), optimize=True)
# lower-priority tier: cyan where vegetation came back (most likely farmland), white where the land was already bare before Period 1
_f = np.load(os.path.join(WORK, "features.npz")); _post = np.nan_to_num(_f["peak2026"], nan=1.0)
r2 = np.zeros((H, W, 4), "uint8"); t2 = lab2 > 0
r2[t2 & (_post > 0.35)] = (0, 229, 255, 115); r2[t2 & (_post <= 0.35)] = (255, 255, 255, 150)
Image.fromarray(r2).save(os.path.join(APP, "rejected.png"), optimize=True)

# ---- "greenest moment of each season": seasonal NDVI peak per year, coloured from bare soil to dense vegetation
feat = np.load(os.path.join(WORK, "features.npz"))
YEARS = (2022, 2023, 2024, 2025, 2026)
STOPS = np.array([[-0.05, 120, 112, 104], [0.10, 201, 178, 140], [0.25, 226, 212, 170], [0.45, 176, 204, 122], [0.65, 86, 160, 82], [0.90, 22, 92, 50]], "float32")
def greenest(a):
    a = np.nan_to_num(a, nan=0.0)
    out = np.dstack([np.interp(a, STOPS[:, 0], STOPS[:, k]) for k in (1, 2, 3)])
    return Image.fromarray(out.astype("uint8"))
for y in YEARS:
    greenest(feat[f"peak{y}"]).save(os.path.join(APP, f"season_{y}.jpg"), quality=82)

# ---- sites: polygons in pixel space + attributes
gdf = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg"))
def rings(geom):
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    out = []
    for pg in polys:
        rs = [[[int(round((x - XMIN) / 10)), int(round((y - YMIN) / 10))] for x, y in pg.exterior.coords]]
        rs += [[[int(round((x - XMIN) / 10)), int(round((y - YMIN) / 10))] for x, y in h.coords] for h in pg.interiors]
        out.append(rs)
    return out
keep = ["site_id", "lat", "lon", "area_m2", "priority_rank", "priority_reason", "status", "evidence_note", "change_type", "confidence", "sensors_used",
        "onset", "onset_from", "onset_to", "ndvi_p1", "ndvi_p2", "sam_deg", "d_bright", "peak_pre", "peak_post", "dist_major_road_m", "priority_score"]
q = pd.read_csv(os.path.join(OUT, "review_queue.csv"))
gq = gdf.merge(pd.DataFrame({"site_id": q.site_id}), on="site_id")
scores = gdf.set_index("site_id")
from scipy import ndimage as ndi
labs = np.arange(1, int(lab.max()) + 1)
pk_by_lab = np.stack([ndi.mean(np.nan_to_num(feat[f"peak{y}"]), lab, labs) for y in YEARS], 1)      # (n_labels, 5)
sites = []
for r in gdf[gdf.tier == "confirmed"].sort_values("priority_rank").itertuples():
    c = r.geometry.representative_point()
    d = {k: getattr(r, k) for k in keep}
    col_, row_ = ~T * (c.x, c.y); l_ = int(lab[int(row_), int(col_)])
    d["pk"] = [round(float(v), 2) for v in pk_by_lab[l_ - 1]] if l_ > 0 else None
    d["px"] = [round((c.x - XMIN) / 10, 1), round((c.y - YMIN) / 10, 1)]
    b = r.geometry.bounds; d["bbox"] = [int((b[0] - XMIN) / 10), int((b[1] - YMIN) / 10), int(np.ceil((b[2] - XMIN) / 10)), int(np.ceil((b[3] - YMIN) / 10))]
    d["poly"] = rings(r.geometry)
    sites.append(d)
json.dump(sites, open(os.path.join(APP, "sites.json"), "w"), separators=(",", ":"), ensure_ascii=False)

# lower-priority tier, loaded by the page only when that list is opened (text is generated by the page from these numbers)
labs2 = np.arange(1, int(lab2.max()) + 1)
pk2 = np.stack([ndi.mean(np.nan_to_num(feat[f"peak{y}"]), lab2, labs2) for y in YEARS], 1)
keep2 = ["site_id", "lat", "lon", "area_m2", "priority_rank", "tier", "confidence", "change_type", "sensors_used", "ndvi_p1", "ndvi_p2", "sam_deg", "d_bright", "peak_pre", "peak_post", "dist_major_road_m", "priority_score"]
sites2 = []
for r in gdf[gdf.tier != "confirmed"].sort_values("priority_rank").itertuples():
    c = r.geometry.representative_point()
    d = {k: getattr(r, k) for k in keep2}
    col_, row_ = ~T * (c.x, c.y); l_ = int(lab2[int(row_), int(col_)])
    d["pk"] = [round(float(v), 2) for v in pk2[l_ - 1]] if l_ > 0 else None
    d["px"] = [round((c.x - XMIN) / 10, 1), round((c.y - YMIN) / 10, 1)]
    b = r.geometry.bounds; d["bbox"] = [int((b[0] - XMIN) / 10), int((b[1] - YMIN) / 10), int(np.ceil((b[2] - XMIN) / 10)), int(np.ceil((b[3] - YMIN) / 10))]
    d["poly"] = rings(r.geometry)
    sites2.append(d)
json.dump(sites2, open(os.path.join(APP, "sites2.json"), "w"), separators=(",", ":"), ensure_ascii=False)

# ---- validation + development points, audit sheets as JPEG
val = gpd.read_file(os.path.join(PACK, "04_validation", "validation_points.gpkg")); dev = gpd.read_file(os.path.join(PACK, "04_validation", "dev_examples.gpkg"))
vr = pd.read_csv(os.path.join(OUT, "validation_results.csv")).fillna("")
aud_dir = os.path.join(ROOT, "docs", "audit"); os.makedirs(os.path.join(APP, "audit"), exist_ok=True)
notes = json.load(open(os.path.join(ROOT, "docs", "audit_notes.json"))) if os.path.exists(os.path.join(ROOT, "docs", "audit_notes.json")) else {}
cube = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r")
def point_series(geom):
    col_, row_ = ~T * (geom.x, geom.y); r_, c_ = int(row_), int(col_)
    v = np.asarray(cube[:, r_ - 1:r_ + 2, c_ - 1:c_ + 2]).reshape(cube.shape[0], -1).astype("float32"); v[v == -32768] = np.nan
    with np.errstate(all="ignore"): m = np.nanmedian(v, 1)
    pk = [round(float(np.nan_to_num(feat[f"peak{y}"][r_, c_])), 2) for y in YEARS]
    return [None if not np.isfinite(x) else int(round(x / 100)) for x in m], pk
import warnings; warnings.simplefilter("ignore")
pts = []
for p in list(dev.itertuples()) + list(val.itertuples()):
    row = vr[vr.point_id == p.point_id]
    d = {"point_id": p.point_id, "split": p.split, "stratum": p.stratum, "reference": getattr(p, "suggested_label", None) or getattr(p, "label", ""),
         "lat": p.lat, "lon": p.lon, "px": [round((p.geometry.x - XMIN) / 10, 1), round((p.geometry.y - YMIN) / 10, 1)],
         "model_output": row.model_output.iloc[0] if len(row) else "", "category": row.category.iloc[0] if len(row) else "",
         "site_id": row.site_id.iloc[0] if len(row) else "", "notes": row.notes.iloc[0] if len(row) else "", "audit": notes.get(p.point_id, ""),
         "tier": row.tier.iloc[0] if len(row) else "", "cat1": row.category_confirmed_only.iloc[0] if len(row) else ""}
    d["ndvi"], d["pk"] = point_series(p.geometry)
    src = os.path.join(aud_dir, p.point_id + ".png")
    if os.path.exists(src): Image.open(src).convert("RGB").save(os.path.join(APP, "audit", p.point_id + ".jpg"), quality=80)
    pts.append(d)
json.dump(pts, open(os.path.join(APP, "points.json"), "w"), separators=(",", ":"), ensure_ascii=False)

# ---- run metadata
info = json.load(open(os.path.join(OUT, "run_info.json")))
sm = pd.read_csv(os.path.join(OUT, "summary_metrics.csv"))
info.update({"p1": P1, "p2": P2, "grid": {"w": W, "h": H, "xmin": XMIN, "ymin": YMIN, "res": 10, "crs": "EPSG:32642"},
             "metrics": {r.metric: r.value for r in sm.itertuples()}, "tiers": gdf.tier.value_counts().to_dict(), "onset_days": {"p1": p1, "p2": p2, "origin": meta[0]["date"]},
             "generated": dt.date.today().isoformat(),
             # Esri World Imagery archive releases for the sub-metre basemap of the dashboard (display only):
             # the last release before Period 1 and the newest one when this was written.
             "wayback": {"tile": "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/{r}/{z}/{y}/{x}",
                         "before": {"rel": 17632, "date": "2023-08-10"}, "now": {"rel": 3692, "date": "2026-11-18"},
                         # timelapse: the last release before each half-year mark
                         "steps": [{"rel": r, "date": d} for r, d in ((10312, "2022-02-24"), (45441, "2022-08-31"), (57965, "2023-02-23"), (17632, "2023-08-10"),
                                   (37965, "2024-02-08"), (32553, "2024-08-15"), (34007, "2025-02-27"), (49999, "2025-07-31"), (64001, "2026-02-26"), (3692, "2026-11-18"))]}})
json.dump(info, open(os.path.join(APP, "meta.json"), "w"), indent=1)

os.makedirs(os.path.join(APP, "outputs"), exist_ok=True)
for f in ("summary_metrics.csv", "validation_results.csv", "review_queue.csv", "candidate_sites.gpkg", "review_queue.geojson"):
    shutil.copy(os.path.join(OUT, f), os.path.join(APP, "outputs", f))
print("sites", len(sites), "tier2", len(sites2), "points", len(pts), {f: os.path.getsize(os.path.join(APP, f)) // 1024 for f in os.listdir(APP) if os.path.isfile(os.path.join(APP, f))})
