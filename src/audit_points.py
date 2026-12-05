"""Audit sheet for every reference point (8 dev + 26 validation): Sentinel-2 before/after, sub-metre imagery
before/after with capture dates (Esri Wayback), and the full NDVI series of the point.

This is reporting only: nothing here feeds back into thresholds. Output: docs/audit/<point_id>.png + docs/audit/index.json
"""
import os, sys, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor
import numpy as np, geopandas as gpd, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from common import PACK, ROOT, WORK, OUT, P1, P2, load_stack
import wayback

AUD = os.path.join(ROOT, "docs", "audit"); os.makedirs(AUD, exist_ok=True)
b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816"); T = prof["transform"]
meta = json.load(open(os.path.join(WORK, "dates.json"))); dates = [dt.date.fromisoformat(m["date"]) for m in meta]
cube = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r")
feat = np.load(os.path.join(WORK, "features.npz"))
D1, D2 = dt.date.fromisoformat(P1), dt.date.fromisoformat(P2)

def s2chip(b, r, c, h=60):
    a = np.dstack([b[k][r - h:r + h, c - h:c + h] for k in ("red", "green", "blue")])
    return np.clip(np.nan_to_num(a) / 0.30, 0, 1) ** 0.8

def hires(lon, lat):
    """(before, after): newest capture on or before Period 1, and newest capture overall."""
    try: frames = [f for f in wayback.history_meta(lon, lat, z=17) if f["src_date"]]
    except Exception: return None, None
    if not frames: return None, None
    before = [f for f in frames if f["src_date"] <= P1]
    fb, fa = (before[-1] if before else frames[0]), frames[-1]
    out = []
    for f in (fb, fa):
        try: im, _ = wayback.mosaic(lon, lat, 17, f["rel"], half_m=250)
        except Exception: im = None
        out.append((im, f))
    return out[0], out[1]

def sheet(p, results):
    r_, c_ = ~T * (p.geometry.x, p.geometry.y); c, r = int(r_), int(c_)
    r, c = int((~T * (p.geometry.x, p.geometry.y))[1]), int((~T * (p.geometry.x, p.geometry.y))[0])
    before, after = hires(p.lon, p.lat)
    v = np.asarray(cube[:, r - 1:r + 2, c - 1:c + 2]).reshape(len(dates), -1).astype("float32"); v[v == -32768] = np.nan
    with np.errstate(all="ignore"): s = np.nanmedian(v, 1) / 10000
    res = results.get(p.point_id, {})
    fig = plt.figure(figsize=(15, 6.6), dpi=110)
    gs = fig.add_gridspec(2, 4, height_ratios=[1.25, 1], hspace=0.28, wspace=0.06, left=0.04, right=0.985, top=0.9, bottom=0.08)
    for k, (b, d) in enumerate(((b1, P1), (b2, P2))):
        ax = fig.add_subplot(gs[0, k]); ax.imshow(s2chip(b, r, c), interpolation="nearest"); ax.plot(60, 60, "o", mfc="none", mec="#ffd400", ms=13, mew=2)
        ax.set_title(f"Sentinel-2  {d}  (1.2 km)", fontsize=10); ax.axis("off")
    for k, item in enumerate((before, after)):
        ax = fig.add_subplot(gs[0, 2 + k]); ax.axis("off")
        if item and item[0] is not None:
            im, f = item; ax.imshow(im); ax.plot(im.size[0] / 2, im.size[1] / 2, "o", mfc="none", mec="#ffd400", ms=13, mew=2)
            ax.set_title(f"Sub-metre capture {f['src_date']}  ({f['provider']}, 500 m)", fontsize=10)
        else: ax.set_title("no sub-metre frame", fontsize=10)
    ax = fig.add_subplot(gs[1, :])
    ok = np.isfinite(s); ax.plot(np.array(dates)[ok], s[ok], "-", color="#9db4d6", lw=1); ax.plot(np.array(dates)[ok], s[ok], "o", color="#1d5bd0", ms=3.5)
    for d, lab in ((D1, "Period 1"), (D2, "Period 2")):
        ax.axvline(d, color="#10181f", lw=1.2, ls="--"); ax.text(d, 0.97, " " + lab, fontsize=9, va="top")
    ax.set_ylim(-0.05, 1.0); ax.set_ylabel("NDVI (3x3 px median)"); ax.grid(alpha=0.25)
    ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_minor_locator(mdates.MonthLocator(bymonth=(4, 7, 10)))
    pre = float(np.fmax(feat["peak2022"], feat["peak2023"])[r, c]); post = float(feat["peak2026"][r, c])
    ax.set_title(f"Sentinel-2 NDVI series, {int(ok.sum())} cloud-free observations   |   seasonal peak {pre:.2f} (2022-23) -> {post:.2f} (2026)", fontsize=10)
    label = getattr(p, "suggested_label", None) or getattr(p, "label", "")
    fig.suptitle(f"{p.point_id}   reference: {label} ({p.stratum})   |   Argus: {res.get('model_output', 'n/a')}   {res.get('category', '')}", fontsize=12, fontweight="bold", x=0.04, ha="left")
    fig.savefig(os.path.join(AUD, f"{p.point_id}.png")); plt.close(fig)
    return {"point_id": p.point_id, "reference": label, "stratum": p.stratum, "lon": p.lon, "lat": p.lat, "peak_pre": round(pre, 2), "peak_post": round(post, 2),
            "hires_before": before[1]["src_date"] if before else None, "hires_after": after[1]["src_date"] if after else None, **{k: res.get(k) for k in ("model_output", "category", "site_id")}}

if __name__ == "__main__":
    val = gpd.read_file(os.path.join(PACK, "04_validation", "validation_points.gpkg")); dev = gpd.read_file(os.path.join(PACK, "04_validation", "dev_examples.gpkg"))
    vr = pd.read_csv(os.path.join(OUT, "validation_results.csv")).fillna("")
    results = {r.point_id: r._asdict() for r in vr.itertuples()}
    pts = list(dev.itertuples()) + list(val.itertuples())
    only = set(sys.argv[1:])
    if only: pts = [p for p in pts if p.point_id in only]
    with ThreadPoolExecutor(6) as ex: list(ex.map(lambda p: wayback.history_meta(p.lon, p.lat, z=17), pts))     # warm the metadata cache in parallel
    idx = [sheet(p, results) for p in pts]
    if not only: json.dump(idx, open(os.path.join(AUD, "index.json"), "w"), indent=1)
    print(len(idx), "sheets")
