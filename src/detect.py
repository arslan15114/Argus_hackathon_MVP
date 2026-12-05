"""Argus core: candidate construction-change sites, 2023-08-17 vs 2025-08-16, New Tashkent pilot area.

Pipeline
  1. Two-date rule on the pack rasters      -> surface changed and is non-vegetated at Period 2
  2. Time-series confirmation (151 scenes)  -> the land carried seasonal vegetation before and it never came back
  3. 8-connected grouping + MMU             -> candidate sites (polygons, EPSG:32642)
  4. Onset dating per pixel                 -> when the vegetation signal dropped for good
  5. Priority score and site-specific text  -> review queue
  6. Self-diagnostic on the 26 validation points (reporting only, nothing is tuned on them)

Every site gets status = requires_review. Imagery shows physical change only.
"""
import os, sys, json, csv, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, geopandas as gpd
import rasterio
from rasterio import features
from scipy import ndimage as ndi
from shapely.geometry import shape
from common import PACK, OUT, WORK, P1, P2, BANDS, load_stack, load_scl, indices
from dating import onset_index

# ---- parameters (chosen on the 8 development points and physical reasoning; see README "Parameters") ----
PRM = dict(
    sam_min_deg=6.0,        # two-date spectral angle; unchanged dev points are <= 2.7 deg, changed >= 8.2 deg
    ndvi_p2_max=0.30,       # non-vegetated at Period 2 (changed dev points with real surface change are <= 0.14)
    peak_pre_min=0.45,      # seasonal NDVI peak in 2022/2023: the land carried vegetation before Period 1
    peak_post_max=0.35,     # seasonal NDVI peak in 2026: vegetation did not return (DEV-04: 0.10, cropland DEV-03: 0.85)
    peak_drop_min=0.25,     # minimum loss of seasonal peak
    mmu_px=10,              # Minimum Mapping Unit: 10 contiguous 10 m pixels = 1,000 m2 (challenge default)
    w_area=0.35, w_recency=0.30, w_green=0.20, w_road=0.15,     # priority weights
)
BAD_SCL = (0, 1, 3, 8, 9, 10, 11)
MAJOR = ("motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link")
D1, D2 = dt.date.fromisoformat(P1), dt.date.fromisoformat(P2)


def main():
    os.makedirs(OUT, exist_ok=True)
    b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816")
    i1, i2 = indices(b1), indices(b2)
    T = prof["transform"]; H, W = prof["height"], prof["width"]

    # ---- masks: inside the pilot boundary, clear on both dates, not open water on both dates
    aoi = gpd.read_file(os.path.join(PACK, "01_aoi", "pilot_boundary.gpkg"))
    inside = features.geometry_mask(aoi.geometry, (H, W), T, invert=True)
    s1, s2 = load_scl("20230817"), load_scl("20250816")
    valid = inside & ~np.isin(s1, BAD_SCL) & ~np.isin(s2, BAD_SCL) & ~((s1 == 6) & (s2 == 6)) & np.isfinite(i1["ndvi"]) & np.isfinite(i2["ndvi"])

    # ---- 1. two-date rule
    a1 = np.stack([b1[k] for k in BANDS]); a2 = np.stack([b2[k] for k in BANDS])
    cosang = (a1 * a2).sum(0) / (np.sqrt((a1 ** 2).sum(0)) * np.sqrt((a2 ** 2).sum(0)) + 1e-9)
    sam = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    two_date = valid & (sam >= PRM["sam_min_deg"]) & (i2["ndvi"] <= PRM["ndvi_p2_max"])

    # ---- 2. time-series confirmation
    f = np.load(os.path.join(WORK, "features.npz"))
    pre = np.fmax(f["peak2022"], f["peak2023"]); post = f["peak2026"]
    confirmed = (pre >= PRM["peak_pre_min"]) & (post <= PRM["peak_post_max"]) & (pre - post >= PRM["peak_drop_min"])
    mask = two_date & confirmed

    # ---- 3. grouping (8-connected) + MMU
    eight = np.ones((3, 3), int)
    def sites_of(m):
        lab, n = ndi.label(m, structure=eight); size = np.bincount(lab.ravel()); keep = size >= PRM["mmu_px"]; keep[0] = False
        return lab, keep, int(keep.sum()), int(size[keep].sum())
    _, _, n_two, px_two = sites_of(two_date)
    lab, keep, n_sites, px_sites = sites_of(mask)
    lab[~keep[lab]] = 0
    funnel = {"aoi_km2": round(float(inside.sum()) / 1e4, 1),
              "two_date_sites": n_two, "two_date_area_ha": round(px_two / 100, 1),
              "confirmed_sites": n_sites, "confirmed_area_ha": round(px_sites / 100, 1)}
    print("funnel", funnel, flush=True)

    # ---- 4. onset dating for site pixels
    meta = json.load(open(os.path.join(WORK, "dates.json"))); dates = [dt.date.fromisoformat(m["date"]) for m in meta]
    days = np.array([(d - dates[0]).days for d in dates])
    cube = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r")
    rr, cc = np.nonzero(lab)
    onset_day = np.full((H, W), np.nan, "float32")
    order = np.argsort(rr, kind="stable"); rr, cc = rr[order], cc[order]
    for s in range(0, len(rr), 200000):
        r, c = rr[s:s + 200000], cc[s:s + 200000]
        r0, r1 = r.min(), r.max() + 1
        block = np.asarray(cube[:, r0:r1, :])[:, r - r0, c].T.astype("float32")          # (N, T)
        block[block == -32768] = np.nan; block /= 10000
        k, gain, m_b, m_a = onset_index(block)
        onset_day[r, c] = (days[k] + days[np.minimum(k + 1, len(days) - 1)]) / 2.0
    day0 = dates[0]
    to_date = lambda d: day0 + dt.timedelta(days=float(d))

    # ---- context: distance to the nearest major road (OSM, context only)
    roads = gpd.read_file(os.path.join(PACK, "03_context", "osm_roads.gpkg"))
    major = roads[roads.highway.isin(MAJOR)]
    road_r = features.rasterize(((g, 1) for g in major.geometry), out_shape=(H, W), transform=T, all_touched=True, dtype="uint8")
    dist_road = ndi.distance_transform_edt(road_r == 0) * 10.0

    # ---- polygons and per-site statistics
    rows = []
    idx = ndi.find_objects(lab)
    shapes = {int(v): shape(g) for g, v in features.shapes(lab.astype("int32"), mask=lab > 0, transform=T, connectivity=8)}
    dn = i2["ndvi"] - i1["ndvi"]; dbr = i2["bright"] - i1["bright"]
    for sid, sl in enumerate(idx, start=1):
        if sl is None or sid not in shapes: continue
        m = lab[sl] == sid; n = int(m.sum())
        g = lambda a: float(np.nanmean(a[sl][m]))
        od = onset_day[sl][m]; od = od[np.isfinite(od)]
        q10, q50, q90 = (np.percentile(od, [10, 50, 90]) if len(od) else (np.nan,) * 3)
        rows.append(dict(geometry=shapes[sid], area_m2=float(n * 100), ndvi_p1=g(i1["ndvi"]), ndvi_p2=g(i2["ndvi"]), d_ndvi=g(dn),
                         sam_deg=g(sam), d_bright=g(dbr), bsi_p2=g(i2["bsi"]), bright_p2=g(i2["bright"]),
                         peak_pre=g(pre), peak_post=g(post), onset=to_date(q50), onset_from=to_date(q10), onset_to=to_date(q90),
                         dist_major_road_m=float(dist_road[sl][m].min())))
    gdf = gpd.GeoDataFrame(rows, crs="EPSG:32642")

    # ---- 5. priority
    months_before_p2 = np.array([(D2 - o).days / 30.44 for o in gdf.onset])
    in_window = np.array([D1 <= o <= D2 for o in gdf.onset])
    gdf["s_area"] = np.clip(np.log10(gdf.area_m2 / 1e4 / 0.1) / 3.0, 0, 1)                  # 0.1 ha -> 0, 100 ha -> 1
    gdf["s_recency"] = np.where(in_window, np.clip(1 - months_before_p2 / 24.0, 0, 1), 0.0)   # started closer to Period 2 = likely still active
    gdf["s_green"] = np.clip((gdf.peak_pre - 0.45) / 0.45, 0, 1)                             # loss of productive cropland / green cover
    gdf["s_road"] = np.clip(1 - gdf.dist_major_road_m / 1000.0, 0, 1)
    gdf["priority_score"] = (PRM["w_area"] * gdf.s_area + PRM["w_recency"] * gdf.s_recency + PRM["w_green"] * gdf.s_green + PRM["w_road"] * gdf.s_road).round(4)
    gdf = gdf.sort_values(["priority_score", "area_m2"], ascending=False).reset_index(drop=True)
    gdf["priority_rank"] = np.arange(1, len(gdf) + 1)
    gdf["site_id"] = [f"CHG-{i:04d}" for i in gdf.priority_rank]
    rep = gdf.geometry.representative_point().to_crs(4326)
    gdf["lat"], gdf["lon"] = rep.y.round(6), rep.x.round(6)
    gdf["period_1"], gdf["period_2"], gdf["status"], gdf["sensors_used"] = P1, P2, "requires_review", "S2"
    early = np.array([o < D1 - dt.timedelta(days=60) for o in gdf.onset])
    gdf["confidence"] = np.where(early, "uncertain", np.where((gdf.peak_post <= 0.25) & np.array([D1 <= o <= D2 for o in gdf.onset]), "high", "medium"))
    gdf["change_type"] = np.where(gdf.bsi_p2 >= 0.05, "earthworks", "other")
    mon = lambda d: d.strftime("%b %Y")
    def reason(r):
        ha = r.area_m2 / 1e4
        size = f"{ha:.1f} ha" if ha >= 1 else f"{r.area_m2:,.0f} m2"
        if r.onset < D1 - dt.timedelta(days=60):
            when = f"vegetation loss began before Period 1 (~{mon(r.onset)}) and the surface kept changing between the two dates"
        else:
            mb = max(0, round((D2 - r.onset).days / 30.44))
            when = f"vegetation lost for good since ~{mon(r.onset)} ({mb} months before Period 2)"
        road = f"{r.dist_major_road_m:,.0f} m from a major road" if r.dist_major_road_m >= 10 else "adjacent to a major road"
        return f"{size} of former vegetated land (seasonal NDVI peak {r.peak_pre:.2f} -> {r.peak_post:.2f}); {when}; {road}"
    def evidence(r):
        span = f"pixel onsets {r.onset_from.strftime('%Y-%m')}..{r.onset_to.strftime('%Y-%m')}"
        cav = "Sentinel-2 only; physical change, not a legal finding."
        if r.confidence == "uncertain": cav = "Onset precedes Period 1: verify that works continued in 2023-2025. " + cav
        return (f"NDVI {r.ndvi_p1:.2f} -> {r.ndvi_p2:.2f}, spectral angle {r.sam_deg:.0f} deg, brightness {r.d_bright:+.2f} between the two dates; "
                f"no regrowth in the 2026 season (peak NDVI {r.peak_post:.2f}); {span}. {cav}")
    gdf["priority_reason"] = [reason(r) for r in gdf.itertuples()]
    gdf["evidence_note"] = [evidence(r) for r in gdf.itertuples()]
    for c in ("onset", "onset_from", "onset_to"): gdf[c] = [d.isoformat() for d in gdf[c]]
    num = ["ndvi_p1", "ndvi_p2", "d_ndvi", "sam_deg", "d_bright", "bsi_p2", "bright_p2", "peak_pre", "peak_post", "dist_major_road_m", "s_area", "s_recency", "s_green", "s_road"]
    gdf[num] = gdf[num].round(3)

    core = ["site_id", "lat", "lon", "area_m2", "period_1", "period_2", "priority_rank", "priority_reason", "status", "evidence_note"]
    extra = ["change_type", "confidence", "sensors_used", "onset", "onset_from", "onset_to", "ndvi_p1", "ndvi_p2", "sam_deg", "d_bright",
             "peak_pre", "peak_post", "dist_major_road_m", "priority_score"]
    gdf[core + extra].to_csv(os.path.join(OUT, "review_queue.csv"), index=False, quoting=csv.QUOTE_MINIMAL)
    gdf[core + extra + ["geometry"]].to_file(os.path.join(OUT, "candidate_sites.gpkg"), layer="candidate_sites", driver="GPKG")
    gdf[core + extra + ["geometry"]].to_crs(4326).to_file(os.path.join(OUT, "review_queue.geojson"), driver="GeoJSON")

    # rasters reused by the map (git-ignored)
    np.savez_compressed(os.path.join(WORK, "detect.npz"), lab=lab.astype("int32"), onset_day=onset_day, two_date=two_date, confirmed=confirmed, sam=sam.astype("float32"))
    json.dump({"funnel": funnel, "params": PRM, "series": {"scenes": len(dates), "from": dates[0].isoformat(), "to": dates[-1].isoformat()}},
              open(os.path.join(OUT, "run_info.json"), "w"), indent=1)

    # ---- 6. self-diagnostic on the 26 validation points
    val = gpd.read_file(os.path.join(PACK, "04_validation", "validation_points.gpkg"))
    sidx = gdf.sindex; res = []
    inv = ~T
    for p in val.itertuples():
        hit = [i for i in sidx.query(p.geometry.buffer(10.0)) if gdf.geometry.iloc[i].distance(p.geometry) <= 10.0]
        flagged = bool(hit)
        if p.suggested_label == "uncertain": cat = "Uncertain cases"
        elif p.suggested_label == "construction_change": cat = "Supported detections" if flagged else "Missed changes"
        else: cat = "False positives" if flagged else "Correctly unchanged"
        c, r = inv * (p.geometry.x, p.geometry.y); r, c = int(r), int(c)
        note = (f"two-date NDVI {i1['ndvi'][r, c]:.2f}->{i2['ndvi'][r, c]:.2f}, SAM {sam[r, c]:.0f} deg; seasonal peak {pre[r, c]:.2f} (2022-23) -> {post[r, c]:.2f} (2026); "
                f"two-date rule {'pass' if two_date[r, c] else 'fail'}, series confirmation {'pass' if confirmed[r, c] else 'fail'}")
        res.append(dict(point_id=p.point_id, suggested_label=p.suggested_label, model_output="requires_review" if flagged else "not_flagged",
                        category=cat, site_id=gdf.site_id.iloc[hit[0]] if hit else "", stratum=p.stratum, lat=round(p.lat, 6), lon=round(p.lon, 6), notes=note))
    vr = pd.DataFrame(res); vr.to_csv(os.path.join(OUT, "validation_results.csv"), index=False)
    counts = vr.category.value_counts().to_dict()

    # ---- summary metrics (template layout)
    tpl = pd.read_csv(os.path.join(PACK, "05_templates", "summary_metrics_template.csv"))
    total = float(gdf.area_m2.sum())
    vals = {"candidate_change_sites_count": len(gdf), "candidate_change_total_area_m2": int(total), "candidate_change_total_area_ha": round(total / 1e4, 2),
            "diag_supported_detections": counts.get("Supported detections", 0), "diag_false_positives": counts.get("False positives", 0),
            "diag_missed_changes": counts.get("Missed changes", 0), "diag_correctly_unchanged": counts.get("Correctly unchanged", 0),
            "diag_uncertain_cases": counts.get("Uncertain cases", 0)}
    tpl["value"] = [vals[m] for m in tpl.metric]
    tpl.loc[tpl.metric == "candidate_change_sites_count", "notes"] = "MMU = 1000 m2 (10 contiguous 10 m pixels), 8-connected, inside pilot boundary"
    tpl.to_csv(os.path.join(OUT, "summary_metrics.csv"), index=False)
    print(tpl[["metric", "value"]].to_string(index=False))
    print(vr[["point_id", "suggested_label", "model_output", "category", "site_id"]].to_string(index=False))
    print("confidence", gdf.confidence.value_counts().to_dict(), "| change_type", gdf.change_type.value_counts().to_dict())
    print("area ha quantiles", (gdf.area_m2 / 1e4).quantile([0.5, 0.9, 0.99, 1]).round(2).tolist())


if __name__ == "__main__":
    main()
