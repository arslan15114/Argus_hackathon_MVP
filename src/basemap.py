"""Local sharp basemap for the dashboard: the whole pilot area on five dates, stored as map tiles.

For each chosen release of the Esri World Imagery archive the script downloads the tiles that cover the
pilot area (Web Mercator, zoom 16, about 1.8 m per pixel), warps the mosaic onto the detection grid
(EPSG:32642) at 2.5 m per pixel and cuts it into tiles the dashboard reads directly:

  app/data/base/<release>/<z>/<x>_<n>.jpg     z = 2 (2.5 m per pixel) ... -3 (80 m per pixel)
  app/data/base.json                          the releases and their dates

With these files the map needs no internet and switches dates instantly. Display only: detection uses
Sentinel-2. The imagery is not redistributed in the repository (Esri terms); a production system would
use the operator's own licensed imagery here.

Usage: python3 src/basemap.py [--force]
"""
import os, sys, io, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from pyproj import Transformer
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
import wayback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app", "data"); BASE = os.path.join(APP, "base")
CACHE = os.path.join(ROOT, "work", "wayback", "base")
# one release per year: the last one before each August, and the newest when this was written
RELEASES = [(45441, "2022-08-31"), (17632, "2023-08-10"), (32553, "2024-08-15"), (49999, "2025-07-31"), (3692, "2026-11-18")]
Z = 16                  # source zoom
MAXZ, MINZ = 2, -3      # map zoom levels written (map zoom 0 = one screen pixel per 10 m Sentinel-2 pixel)
R = 20037508.342789244  # half the Web Mercator world, metres


def fetch(rel, z, x, y):
    """One archive tile as an RGB array, or None. Releases that did not change a tile redirect to the release
    that last did, so the cache is keyed by the redirect target and shared between dates."""
    url = wayback.TILE.format(rel=rel, z=z, y=y, x=x)
    try:
        r = wayback.S.get(url, timeout=60, allow_redirects=False)
        key = r.headers["Location"].split("/tile/")[1].replace("/", "_") if r.status_code in (301, 302) else f"{rel}_{z}_{y}_{x}"
        p = os.path.join(CACHE, key + ".jpg")
        if not os.path.exists(p):
            if r.status_code != 200: r = wayback.get(url)
            if r.status_code != 200: return None
            with open(p + ".part", "wb") as f: f.write(r.content)
            os.replace(p + ".part", p)
        return np.asarray(Image.open(p).convert("RGB"))
    except Exception:
        return None


def tile_or_parent(rel, x, y):
    t = fetch(rel, Z, x, y)
    if t is not None: return t
    for up in (1, 2):                                   # a missing tile is cut from its parent
        k = 2 ** up; p = fetch(rel, Z - up, x // k, y // k)
        if p is not None:
            w = 256 // k; c = p[(y % k) * w:(y % k + 1) * w, (x % k) * w:(x % k + 1) * w]
            return np.asarray(Image.fromarray(c).resize((256, 256), Image.BICUBIC))
    return None


def build(rel, grid):
    W, H, xmin, ymin = grid["w"], grid["h"], grid["xmin"], grid["ymin"]; xmax, ymax = xmin + 10 * W, ymin + 10 * H
    to_ll = Transformer.from_crs(32642, 4326, always_xy=True)
    lon, lat = to_ll.transform([xmin, xmax, xmin, xmax], [ymin, ymin, ymax, ymax])
    n = 2 ** Z
    tx = [(l + 180) / 360 * n for l in lon]; ty = [(1 - math.asinh(math.tan(math.radians(a))) / math.pi) / 2 * n for a in lat]
    x0, x1, y0, y1 = int(min(tx)) - 1, int(max(tx)) + 1, int(min(ty)) - 1, int(max(ty)) + 1
    mos = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256, 3), "uint8")
    jobs = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    miss = 0
    with ThreadPoolExecutor(24) as ex:
        for k, ((x, y), t) in enumerate(zip(jobs, ex.map(lambda j: tile_or_parent(rel, *j), jobs)), 1):
            if k % 400 == 0: print(f"    {k} of {len(jobs)} tiles", flush=True)
            if t is None: miss += 1; continue
            mos[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = t
    res = 2 * R / (n * 256)                              # Mercator metres per source pixel
    src_t = from_origin(-R + x0 * 256 * res, R - y0 * 256 * res, res, res)
    k = 2 ** MAXZ; out = np.zeros((3, H * k, W * k), "uint8")
    reproject(np.moveaxis(mos, 2, 0), out, src_transform=src_t, src_crs="EPSG:3857",
              dst_transform=from_origin(xmin, ymax, 10 / k, 10 / k), dst_crs="EPSG:32642", resampling=Resampling.bilinear)
    img = Image.fromarray(np.moveaxis(out, 0, 2)); count = 0
    for z in range(MAXZ, MINZ - 1, -1):
        w, h = img.size; d = os.path.join(BASE, str(rel), str(z)); os.makedirs(d, exist_ok=True)
        for x in range(math.ceil(w / 256)):
            for nrow in range(1, math.ceil(h / 256) + 1):   # rows are counted from the bottom edge, as the map does
                img.crop((x * 256, h - nrow * 256, (x + 1) * 256, h - (nrow - 1) * 256)).save(os.path.join(d, f"{x}_{nrow}.jpg"), quality=78)
                count += 1
        img = img.resize((max(1, w // 2), max(1, h // 2)), Image.LANCZOS)
    return len(jobs), miss, count


if __name__ == "__main__":
    grid = json.load(open(os.path.join(APP, "meta.json")))["grid"]
    os.makedirs(CACHE, exist_ok=True); os.makedirs(BASE, exist_ok=True)
    idx = os.path.join(APP, "base.json")
    done = json.load(open(idx))["steps"] if os.path.exists(idx) and "--force" not in sys.argv else []
    for rel, date in RELEASES:
        if any(s["rel"] == rel for s in done): print(f"{date}: already there"); continue
        print(f"{date}: downloading ({len(done) + 1} of {len(RELEASES)})", flush=True)
        n, miss, count = build(rel, grid)
        if miss > n * 0.2: print(f"{date}: {miss} of {n} source tiles missing, skipped"); continue
        done.append({"rel": rel, "date": date}); done.sort(key=lambda s: s["date"])
        json.dump({"steps": done, "maxz": MAXZ, "minz": MINZ, "m_per_px": 10 / 2 ** MAXZ}, open(idx, "w"))
        print(f"{date}: {n} source tiles ({miss} missing) -> {count} map tiles", flush=True)
    print("basemap for", len(done), "dates")
