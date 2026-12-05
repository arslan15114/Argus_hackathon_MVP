"""Live check of any location in the pilot area: what does Argus say about this point, and why?

Usage:  python3 src/inspect_point.py LAT LON            (e.g. python3 src/inspect_point.py 41.2907 69.4843)
Prints the rule trace (two-date rule, time-series confirmation, tier, matching site) and saves
work/inspect_<lat>_<lon>.png with the two Sentinel-2 images and the full NDVI series of the point.
Runs offline in a few seconds once the cube exists (fetch_series.py, build_cube.py, features.py, detect.py).
"""
import os, sys, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, geopandas as gpd
from shapely.geometry import Point
from pyproj import Transformer
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from common import OUT, WORK, P1, P2, BANDS, load_stack, indices
from detect import PRM

def main(lat, lon):
    b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816"); T = prof["transform"]
    x, y = Transformer.from_crs(4326, 32642, always_xy=True).transform(lon, lat)
    c, r = ~T * (x, y); r, c = int(r), int(c)
    if not (0 <= r < prof["height"] and 0 <= c < prof["width"]): sys.exit("The point is outside the pilot grid.")
    i1, i2 = indices(b1), indices(b2)
    a1 = np.array([b1[k][r, c] for k in BANDS]); a2 = np.array([b2[k][r, c] for k in BANDS])
    sam = float(np.degrees(np.arccos(np.clip((a1 * a2).sum() / (np.linalg.norm(a1) * np.linalg.norm(a2) + 1e-9), -1, 1))))
    f = np.load(os.path.join(WORK, "features.npz"))
    pk = {yr: float(f[f"peak{yr}"][r, c]) for yr in (2022, 2023, 2024, 2025, 2026)}
    pre, post = max(pk[2022], pk[2023]), pk[2026]
    two = sam >= PRM["sam_min_deg"] and i2["ndvi"][r, c] <= PRM["ndvi_p2_max"]
    conf = pre >= PRM["peak_pre_min"] and post <= PRM["peak_post_max"] and pre - post >= PRM["peak_drop_min"]
    gdf = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg")); p = Point(x, y)
    hit = gdf[gdf.distance(p) <= 10.0].sort_values("priority_rank")
    print(f"Point {lat:.5f}, {lon:.5f}  (grid row {r}, col {c})")
    print(f"  NDVI {P1}: {i1['ndvi'][r, c]:.2f}   NDVI {P2}: {i2['ndvi'][r, c]:.2f}   spectral angle: {sam:.1f} deg")
    print(f"  two-date rule (angle >= {PRM['sam_min_deg']} deg and NDVI on Period 2 <= {PRM['ndvi_p2_max']}): {'PASS' if two else 'fail'}")
    print("  seasonal NDVI peaks: " + "  ".join(f"{k}: {v:.2f}" for k, v in pk.items()))
    print(f"  time-series confirmation (peak before >= {PRM['peak_pre_min']}, peak 2026 <= {PRM['peak_post_max']}, drop >= {PRM['peak_drop_min']}): {'PASS' if conf else 'fail'}")
    if len(hit):
        h = hit.iloc[0]
        print(f"  -> inside or within 10 m of {h.site_id}: tier '{h.tier}', priority {h.priority_rank} of {len(gdf)}, {h.area_m2:,.0f} m2, status {h.status}")
        print(f"     {h.priority_reason}")
    else:
        print("  -> not in any candidate site (after the 1,000 m2 minimum mapping unit)")
    meta = json.load(open(os.path.join(WORK, "dates.json"))); dates = [dt.date.fromisoformat(m["date"]) for m in meta]
    cube = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r")
    v = np.asarray(cube[:, max(0, r - 1):r + 2, max(0, c - 1):c + 2]).reshape(len(dates), -1).astype("float32"); v[v == -32768] = np.nan
    with np.errstate(all="ignore"): s = np.nanmedian(v, 1) / 10000
    fig = plt.figure(figsize=(13, 6), dpi=110); gs = fig.add_gridspec(2, 2, height_ratios=[1.2, 1], hspace=0.3, wspace=0.05, left=0.05, right=0.98, top=0.9, bottom=0.08)
    for k, (b, d) in enumerate(((b1, P1), (b2, P2))):
        ax = fig.add_subplot(gs[0, k]); h = 60
        chip = np.dstack([b[n][max(0, r - h):r + h, max(0, c - h):c + h] for n in ("red", "green", "blue")])
        ax.imshow(np.clip(np.nan_to_num(chip) / 0.30, 0, 1) ** 0.8, interpolation="nearest"); ax.plot(min(c, h), min(r, h), "o", mfc="none", mec="#00e5ff", ms=13, mew=2)
        ax.set_title(f"Sentinel-2  {d}  (1.2 km)", fontsize=10); ax.axis("off")
    ax = fig.add_subplot(gs[1, :]); ok = np.isfinite(s)
    ax.plot(np.array(dates)[ok], s[ok], "-", color="#9db4d6", lw=1); ax.plot(np.array(dates)[ok], s[ok], "o", color="#17242b", ms=3.5)
    for d, lab in ((dt.date.fromisoformat(P1), "first image"), (dt.date.fromisoformat(P2), "second image")):
        ax.axvline(d, color="#17242b", lw=1.2, ls="--"); ax.text(d, 0.97, " " + lab, fontsize=9, va="top")
    ax.set_ylim(-0.05, 1.0); ax.set_ylabel("NDVI (3x3 px median)"); ax.grid(alpha=0.25); ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.set_title(f"{int(ok.sum())} cloud-free observations   |   seasonal peak {pre:.2f} (2022-23) -> {post:.2f} (2026)", fontsize=10)
    fig.suptitle(f"{lat:.5f}, {lon:.5f}   two-date rule: {'pass' if two else 'fail'}   confirmation: {'pass' if conf else 'fail'}" + (f"   site {hit.iloc[0].site_id} ({hit.iloc[0].tier})" if len(hit) else "   no site"), fontsize=12, fontweight="bold", x=0.05, ha="left")
    out = os.path.join(WORK, f"inspect_{lat:.5f}_{lon:.5f}.png"); fig.savefig(out); print("  figure:", out)

if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(float(sys.argv[1]), float(sys.argv[2]))
