"""Per-site evidence for the dashboard and for our own precision audit.

  app/data/series.json                NDVI series (site median) for every candidate site
  app/data/hires/<site_id>_a.jpg/_b.jpg   sub-metre imagery before / after with the site outline (top-N sites)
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
    """Clean sub-metre frames for the dashboard (outline is drawn by the page) and one annotated before|after sheet per site
    in work/ai_input/ (input for the visual briefs)."""
    c = row.geometry.representative_point(); lon, lat = TO_LL.transform(c.x, c.y)
    minx, miny, maxx, maxy = row.geometry.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2                       # frame is centred on the bounding box
    lon, lat = TO_LL.transform(cx, cy)
    half = float(np.clip(max(maxx - minx, maxy - miny) * 0.75, 150, 900))
    z = 19 if half <= 160 else (18 if half <= 330 else (17 if half <= 660 else 16))
    try: frames = [f for f in wayback.history_meta(lon, lat, z=17) if f["src_date"]]
    except Exception: return None
    if not frames: return None
    before = [f for f in frames if f["src_date"] <= P1]
    fb, fa = (before[-1] if before else frames[0]), frames[-1]
    info = {"half_m": round(half), "cx": round(cx, 1), "cy": round(cy, 1)}
    k = 1024 / (2 * half)
    def ring(coords, kk): return [((x - cx + half) * kk, (cy - y + half) * kk) for x, y in coords]
    polys = [row.geometry] if row.geometry.geom_type == "Polygon" else list(row.geometry.geoms)
    sheet = Image.new("RGB", (1290, 676), (255, 255, 255)); ds = ImageDraw.Draw(sheet)
    for n, (tag, f) in enumerate((("a", fb), ("b", fa))):
        im = None
        for zz in range(z, 15, -1):                                     # some releases have no tiles at the deepest zoom: step down until the frame is complete
            try: cand, mpp = wayback.mosaic(lon, lat, zz, f["rel"], half_m=half)
            except Exception: continue
            g = np.asarray(cand.convert("L").resize((64, 64)))
            if cand.size[0] >= 16 and (g < 8).mean() < 0.03: im = cand; break
        if im is None: return None
        im = im.resize((1024, 1024), Image.LANCZOS)
        im.save(os.path.join(HI, f"{row.site_id}_{tag}.jpg"), quality=86)
        info[tag] = {"date": f["src_date"], "provider": f["provider"], "res": f["res"]}
        sm = im.resize((640, 640), Image.LANCZOS); d = ImageDraw.Draw(sm)
        for pg in polys: d.line(ring(pg.exterior.coords, 640 / (2 * half)), fill=(255, 212, 0), width=3)
        sheet.paste(sm, (n * 650, 36)); ds.text((n * 650 + 4, 10), f"{'BEFORE' if n == 0 else 'AFTER'}  captured {f['src_date']}  ({2 * round(half)} m across, north up)", fill=(0, 0, 0))
    os.makedirs(os.path.join(WORK, "ai_input"), exist_ok=True)
    sheet.save(os.path.join(WORK, "ai_input", f"{row.site_id}.jpg"), quality=85)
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
        for row, info in zip(sel.itertuples(), ex.map(hires_for, list(sel.itertuples()))):
            if info: meta[row.site_id] = info
    json.dump(meta, open(p, "w"), separators=(",", ":"))
    print("hires for", len(meta), "sites")
