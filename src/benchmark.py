"""Method benchmark: classical two-date baselines against the Argus steps, on identical terms.

Every method runs on the same two pack rasters, the same validity mask, the same grouping (8-connected,
MMU 1,000 m2) and is scored with the same challenge rule (a point is flagged if it lies inside a site or
within 10 m of one). Baseline thresholds are set on the 8 development points only, with one fixed recipe;
the 26 validation points are used for reporting.

  outputs/benchmark.csv      one row per method
  app/data/bench.json        the same table plus thresholds, development-point values and timings (dashboard page)

This is a sample check on 26 points whose labels are not expert-verified. It is not area-wide accuracy.
Usage: python3 src/benchmark.py        (needs the data pack and work/features.npz, work/detect.npz)
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, geopandas as gpd
from rasterio import features
from scipy import ndimage as ndi
from shapely.geometry import box
from shapely.ops import unary_union
from common import ROOT, PACK, OUT, WORK, BANDS, load_stack, load_scl, indices
from detect import PRM, BAD_SCL

EIGHT = np.ones((3, 3), int)


def sites_of(mask):
    """8-connected grouping + MMU. Returns the boolean raster of kept sites, their count and area in ha."""
    lab, _ = ndi.label(mask, structure=EIGHT)
    size = np.bincount(lab.ravel()); keep = size >= PRM["mmu_px"]; keep[0] = False
    return keep[lab], int(keep.sum()), float(size[keep].sum()) / 100.0


def flagged(kept, T, pt, reach=10.0):
    """Challenge matching rule: inside a site or within 10 m of one. Site cells are 10 m squares."""
    c, r = ~T * (pt.x, pt.y); r, c = int(r), int(c)
    cells = []
    for rr in range(max(r - 3, 0), min(r + 4, kept.shape[0])):
        for cc in range(max(c - 3, 0), min(c + 4, kept.shape[1])):
            if kept[rr, cc]:
                x0, y0 = T * (cc, rr); x1, y1 = T * (cc + 1, rr + 1)
                cells.append(box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
    return bool(cells) and unary_union(cells).distance(pt) <= reach


def diagnose(kept, T, pts):
    out = dict(supported=0, false_positives=0, missed=0, correctly_unchanged=0, uncertain=0)
    for p in pts.itertuples():
        f = flagged(kept, T, p.geometry)
        if p.suggested_label == "construction_change": out["supported" if f else "missed"] += 1
        elif p.suggested_label == "unchanged": out["false_positives" if f else "correctly_unchanged"] += 1
        else: out["uncertain"] += 1
    return out


def dev_threshold(score, T, dev):
    """One recipe for every baseline: the midpoint between the highest score of an unchanged development point
    and the lowest score of a changed development point above it."""
    val = {}
    for p in dev.itertuples():
        c, r = ~T * (p.geometry.x, p.geometry.y); val[p.point_id] = float(score[int(r), int(c)])
    unch = max(val[p.point_id] for p in dev.itertuples() if p.label == "unchanged")
    above = [val[p.point_id] for p in dev.itertuples() if p.label == "construction_change" and val[p.point_id] > unch]
    return (unch + min(above)) / 2.0, val


def main():
    b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816")
    i1, i2 = indices(b1), indices(b2); T = prof["transform"]; H, W = prof["height"], prof["width"]
    aoi = gpd.read_file(os.path.join(PACK, "01_aoi", "pilot_boundary.gpkg"))
    inside = features.geometry_mask(aoi.geometry, (H, W), T, invert=True)
    s1, s2 = load_scl("20230817"), load_scl("20250816")
    valid = inside & ~np.isin(s1, BAD_SCL) & ~np.isin(s2, BAD_SCL) & ~((s1 == 6) & (s2 == 6)) & np.isfinite(i1["ndvi"]) & np.isfinite(i2["ndvi"])
    aoi_ha = float(inside.sum()) / 100.0

    a1 = np.stack([b1[k] for k in BANDS]); a2 = np.stack([b2[k] for k in BANDS])
    cosang = (a1 * a2).sum(0) / (np.sqrt((a1 ** 2).sum(0)) * np.sqrt((a2 ** 2).sum(0)) + 1e-9)
    sam = np.degrees(np.arccos(np.clip(cosang, -1, 1)))                  # spectral angle, degrees
    ndvi_drop = i1["ndvi"] - i2["ndvi"]                                  # NDVI differencing
    cva = np.sqrt(((a2 - a1) ** 2).sum(0))                               # change vector magnitude, reflectance units

    dev = gpd.read_file(os.path.join(PACK, "04_validation", "dev_examples.gpkg"))
    val = gpd.read_file(os.path.join(PACK, "04_validation", "validation_points.gpkg"))
    z = np.load(os.path.join(WORK, "detect.npz"))
    confirmed_sites = z["lab"] > 0; queue_sites = confirmed_sites | (z["lab2"] > 0)

    t_ndvi, v_ndvi = dev_threshold(ndvi_drop, T, dev)
    t_cva, v_cva = dev_threshold(cva, T, dev)
    _, v_sam = dev_threshold(sam, T, dev)

    methods = [
        ("ndvi_diff", "NDVI differencing", "two dates", f"NDVI drop >= {t_ndvi:.2f}", valid & (ndvi_drop >= t_ndvi), False),
        ("cva", "Change vector magnitude", "two dates", f"6-band change magnitude >= {t_cva:.3f}", valid & (cva >= t_cva), False),
        ("sam", "Spectral angle", "two dates", f"angle >= {PRM['sam_min_deg']:.0f} deg", valid & (sam >= PRM["sam_min_deg"]), False),
        ("argus_step1", "Argus step 1: angle and no vegetation at Period 2", "two dates",
         f"angle >= {PRM['sam_min_deg']:.0f} deg and NDVI at Period 2 <= {PRM['ndvi_p2_max']:.2f}",
         valid & (sam >= PRM["sam_min_deg"]) & (i2["ndvi"] <= PRM["ndvi_p2_max"]), False),
        ("argus_confirmed", "Argus tier 1: confirmed by the time series", "149 dates",
         "step 1 and seasonal peak: >= 0.45 before, <= 0.35 in 2026, drop >= 0.25", confirmed_sites, True),
        ("argus_queue", "Argus review queue: tier 1 first, then tier 2", "149 dates",
         "tier 1 ranked first; unconfirmed step-1 change kept at lower priority", queue_sites, True),
    ]
    rows = []
    for key, name, inputs, rule, mask, grouped in methods:
        if grouped: kept, n, ha = mask, None, float(mask.sum()) / 100.0
        else: kept, n, ha = sites_of(mask)
        d = diagnose(kept, T, val)
        rows.append(dict(method=key, name=name, inputs=inputs, rule=rule, sites=n, area_ha=round(ha, 1),
                         share_of_area_pct=round(100.0 * ha / aoi_ha, 1), **d,
                         dev_changed_flagged=sum(flagged(kept, T, p.geometry) for p in dev.itertuples() if p.label == "construction_change"),
                         dev_unchanged_flagged=sum(flagged(kept, T, p.geometry) for p in dev.itertuples() if p.label == "unchanged")))
    q = pd.read_csv(os.path.join(OUT, "review_queue.csv"))
    for r in rows:                                                       # site counts of the Argus rows come from the queue itself
        if r["method"] == "argus_confirmed": r["sites"] = int((q.tier == "confirmed").sum())
        if r["method"] == "argus_queue": r["sites"] = int(len(q))

    # consistency with the official outputs: the benchmark must reproduce the submitted sample check
    sm = pd.read_csv(os.path.join(OUT, "summary_metrics.csv")).set_index("metric").value
    aq = [r for r in rows if r["method"] == "argus_queue"][0]
    assert [aq["supported"], aq["false_positives"], aq["missed"], aq["correctly_unchanged"], aq["uncertain"]] == \
        [int(sm[k]) for k in ("diag_supported_detections", "diag_false_positives", "diag_missed_changes", "diag_correctly_unchanged", "diag_uncertain_cases")], "benchmark and summary_metrics.csv disagree"

    # The organisers' own example baseline, as shown in the pitch training (output of their verify_ch2_pack.py).
    # Quoted for reference; it was not re-run here.
    rows.insert(0, dict(method="organizer_baseline", name="Organisers' example baseline (reported, not re-run)", inputs="two dates", rule="not published",
                        sites=6340, area_ha=11185.8, share_of_area_pct=round(100.0 * 11185.8 / aoi_ha, 1), supported=7, false_positives=0, missed=3,
                        correctly_unchanged=10, uncertain=6, dev_changed_flagged=None, dev_unchanged_flagged=None))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "benchmark.csv"), index=False)
    dev_vals = [dict(point_id=p.point_id, label=p.label, ndvi_drop=round(v_ndvi[p.point_id], 3), cva=round(v_cva[p.point_id], 3),
                     sam_deg=round(v_sam[p.point_id], 1)) for p in dev.itertuples()]
    json.dump(dict(aoi_ha=round(aoi_ha, 1), n_validation=int(len(val)), methods=rows, dev=dev_vals,
                   thresholds=dict(ndvi_drop=round(t_ndvi, 3), cva=round(t_cva, 4), sam_deg=PRM["sam_min_deg"]),
                   recipe="midpoint between the highest unchanged and the lowest changed development point above it"),
              open(os.path.join(ROOT, "app", "data", "bench.json"), "w"), indent=1)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(dev_vals).to_string(index=False)); print()
    print(df.drop(columns=["rule", "inputs", "method"]).to_string(index=False))


if __name__ == "__main__":
    main()
