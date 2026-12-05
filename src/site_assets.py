"""Per-site evidence for the dashboard and for our own precision audit.

  app/data/series.json                NDVI series (site median) for every candidate site
  app/data/hires/<site_id>_<k>.jpg    every sub-metre capture since 2022, oldest first (top-N sites)
  app/data/hires.json                 capture dates and providers of those frames

Sub-metre imagery: Esri World Imagery Wayback, capture date read from tile metadata.
Usage: python3 site_assets.py [N_top=40] [extra site ids ...]
"""
import os, sys, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor
import numpy as np, geopandas as gpd
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from pyproj import Transformer
from common import ROOT, OUT, WORK, P1, P2
import wayback

APP = os.path.join(ROOT, "app", "data"); HI = os.path.join(APP, "hires"); os.makedirs(HI, exist_ok=True)
TO_LL = Transformer.from_crs(32642, 4326, always_xy=True)


def series_json(gdf):
    meta = json.load(open(os.path.join(WORK, "dates.json"))); dates = [m["date"] for m in meta]
    cube = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r")
    z = np.load(os.path.join(WORK, "detect.npz")); lab = z["lab"]
    # map raster labels to site ids through a point inside each polygon
    import rasterio
    from common import load_stack
    _, prof = load_stack("20230817"); T = prof["transform"]
    rep = gdf.geometry.representative_point()
    lab_of = {}
    for sid, p in zip(gdf.site_id, rep):
        c, r = ~T * (p.x, p.y); lab_of[int(lab[int(r), int(c)])] = sid
    out = {}
    objs = ndi.find_objects(lab)
    for l, sl in enumerate(objs, start=1):
        if sl is None or l not in lab_of: continue
        m = lab[sl] == l
        block = np.asarray(cube[(slice(None),) + sl])[:, m].astype("float32"); block[block == -32768] = np.nan
        with np.errstate(all="ignore"): s = np.nanmedian(block, 1)
        share = np.isfinite(block).mean(1)
        s[share < 0.5] = np.nan                                         # need at least half of the site cloud-free
        out[lab_of[l]] = [None if not np.isfinite(v) else int(round(v / 100)) for v in s]      # NDVI * 100
    json.dump({"dates": dates, "ndvi": out}, open(os.path.join(APP, "series.json"), "w"), separators=(",", ":"))
    print("series for", len(out), "sites")


def hires_for(row):
    """Every sub-metre capture of the site since 2022 (at most 5, evenly spread), as clean 1024 px frames.
    The page draws the outline itself. hires.json: {half_m, cx, cy, frames: [{date, provider, res}], a: index of the
    last frame on or before Period 1, b: index of the newest frame}."""
    minx, miny, maxx, maxy = row.geometry.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2                       # frame is centred on the bounding box
    lon, lat = TO_LL.transform(cx, cy)
    half = float(np.clip(max(maxx - minx, maxy - miny) * 0.75, 150, 900))
    z = 19 if half <= 160 else (18 if half <= 330 else (17 if half <= 660 else 16))
    try: frames = [f for f in wayback.history_meta(lon, lat, z=17) if f["src_date"]]
    except Exception: return None
    if not frames: return None
    before = [f for f in frames if f["src_date"] <= P1]
    first = before[-1] if before else frames[0]
    sel = [f for f in frames if f["src_date"] >= first["src_date"]]
    older = [f for f in frames if "2022-01-01" <= f["src_date"] < first["src_date"]]
    sel = older[-1:] + sel                                              # one earlier frame for context when it exists
    if len(sel) > 5:
        idx = sorted(set([0, len(sel) - 1] + [round(k * (len(sel) - 1) / 4) for k in range(5)]))
        if sel.index(first) not in idx: idx = sorted(set(idx[:-2] + [sel.index(first), len(sel) - 1]))
        sel = [sel[k] for k in idx]
    info = {"half_m": round(half), "cx": round(cx, 1), "cy": round(cy, 1), "frames": []}
    for f in sel:
        im = None
        for zz in range(z, 15, -1):                                     # some releases have no tiles at the deepest zoom: step down until the frame is complete
            try: cand, mpp = wayback.mosaic(lon, lat, zz, f["rel"], half_m=half)
            except Exception: continue
            g = np.asarray(cand.convert("L").resize((64, 64)))
            if cand.size[0] >= 16 and (g < 8).mean() < 0.03: im = cand; break
        if im is None: continue
        k = len(info["frames"])
        im.resize((1024, 1024), Image.LANCZOS).save(os.path.join(HI, f"{row.site_id}_{k}.jpg"), quality=80)
        info["frames"].append({"date": f["src_date"], "provider": f["provider"], "res": f["res"]})
    if len(info["frames"]) < 2: return None
    dates = [f["date"] for f in info["frames"]]
    info["a"] = max([k for k, d in enumerate(dates) if d <= P1] or [0]); info["b"] = len(dates) - 1
    return info


if __name__ == "__main__":
    gdf = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg"))
    args = sys.argv[1:]
    n = int(args[0]) if args and args[0].isdigit() else 40
    extra = set(a for a in args if not a.isdigit())
    if "--no-series" not in extra: series_json(gdf)
    sel = gdf[(gdf.priority_rank <= n) | gdf.site_id.isin(extra)]
    p = os.path.join(APP, "hires.json"); meta = json.load(open(p)) if os.path.exists(p) else {}
    with ThreadPoolExecutor(6) as ex:
        for k, (row, info) in enumerate(zip(sel.itertuples(), ex.map(hires_for, list(sel.itertuples()))), 1):
            if info: meta[row.site_id] = info
            if len(sel): print(f"    site {k} of {len(sel)}: {row.site_id}" + ("" if info else " (no frames)"), flush=True)
            json.dump(meta, open(p + ".part", "w"), separators=(",", ":")); os.replace(p + ".part", p)   # the 3D dossier opens site by site
    json.dump(meta, open(p + ".part", "w"), separators=(",", ":")); os.replace(p + ".part", p)
    if len(sel) and meta: open(os.path.join(HI, ".complete"), "w").write("ok\n")                       # marks a finished download
    print("hires for", len(meta), "sites")
