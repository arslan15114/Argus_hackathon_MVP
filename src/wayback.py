"""Esri World Imagery Wayback: list releases, fetch tile mosaics, read acquisition dates.
Used only to audit points and top sites against sub-metre imagery (capture date from tile metadata, not the release date)."""
import re, math, io, time, json, os, hashlib
import requests
from PIL import Image
CAP = "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/WMTS/1.0.0/WMTSCapabilities.xml"
TILE = "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/{rel}/{z}/{y}/{x}"
S = requests.Session()
_WORK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "wayback")

def get(url, **kw):
    for a in range(5):
        try:
            r = S.get(url, timeout=60, **kw)
            if r.status_code in (200, 404): return r
        except Exception as e:
            err = e
        time.sleep(1.5 * (a + 1))
    raise RuntimeError("failed " + url)

def releases(cache=None):
    cache = cache or os.path.join(_WORK, "releases.json"); os.makedirs(_WORK, exist_ok=True)
    if os.path.exists(cache): return json.load(open(cache))
    xml = get(CAP).text
    out = []
    for layer in re.findall(r"<Layer>(.*?)</Layer>", xml, flags=re.S):
        t = re.search(r"<ows:Title>(.*?)</ows:Title>", layer).group(1)
        m = re.search(r"MapServer/tile/(\d+)/", layer)
        d = re.search(r"(\d{4}-\d{2}-\d{2})", t)
        ident = re.search(r"<ows:Identifier>(.*?)</ows:Identifier>", layer).group(1)
        if m and d: out.append({"rel": int(m.group(1)), "date": d.group(1), "id": ident})
    out.sort(key=lambda r: r["date"])
    json.dump(out, open(cache, "w"))
    return out

def tile_xy(lon, lat, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y

def mosaic(lon, lat, z, rel, half_m=130, cache=None):
    """Square crop centred on lon/lat, half-size in metres. Returns (PIL image, metres per pixel)."""
    cache = cache or os.path.join(_WORK, "tiles"); os.makedirs(cache, exist_ok=True)
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
    fx, fy = tile_xy(lon, lat, z)
    r = half_m / mpp / 256
    x0, x1, y0, y1 = int(math.floor(fx - r)), int(math.floor(fx + r)), int(math.floor(fy - r)), int(math.floor(fy + r))
    canvas = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            p = f"{cache}/{rel}_{z}_{ty}_{tx}.jpg"
            if not os.path.exists(p):
                resp = get(TILE.format(rel=rel, z=z, y=ty, x=tx))
                if resp.status_code != 200: continue
                open(p, "wb").write(resp.content)
            try: canvas.paste(Image.open(p).convert("RGB"), ((tx - x0) * 256, (ty - y0) * 256))
            except Exception: pass
    cx, cy = (fx - x0) * 256, (fy - y0) * 256
    hp = half_m / mpp
    return canvas.crop((int(cx - hp), int(cy - hp), int(cx + hp), int(cy + hp))), mpp

def src_date(lon, lat, rel_id, z=17):
    """Acquisition date of the imagery shown in a release at a point (None if unknown)."""
    m = re.match(r"WB_(\d{4})_R(\d+)", rel_id)
    if not m: return None
    svc = f"World_Imagery_Metadata_{m.group(1)}_r{m.group(2)}"
    url = f"https://metadata.maptiles.arcgis.com/arcgis/rest/services/{svc}/MapServer/{23 - z}/query"
    try: r = get(url, params={"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                         "outFields": "SRC_DATE2,SRC_DATE,SRC_RES,NICE_NAME,NICE_DESC", "returnGeometry": "false", "f": "json"})
    except Exception: return None
    try:
        f = r.json()["features"]
        return f[0]["attributes"] if f else None
    except Exception:
        return None

TILEMAP = "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tilemap/{rel}/{z}/{y}/{x}"
def distinct_releases(lon, lat, z=18):
    """Releases in which the tile at this point actually changed (newest first)."""
    rs = releases(); by_rel = {r["rel"]: r for r in rs}
    order = [r["rel"] for r in rs]            # oldest..newest
    fx, fy = tile_xy(lon, lat, z); x, y = int(fx), int(fy)
    out, i = [], len(order) - 1
    while i >= 0:
        rel = order[i]
        try: d = get(TILEMAP.format(rel=rel, z=z, y=y, x=x)).json()
        except Exception: d = {}
        if not d.get("data") or not d["data"][0]:
            i -= 1; continue
        sel = d.get("select", [rel])[0] if d.get("select") else rel
        if sel in by_rel:
            out.append(by_rel[sel]); i = order.index(sel) - 1
        else:
            out.append(by_rel[rel]); i -= 1
    return out

def history_meta(lon, lat, z=18, cache=None):
    """Distinct acquisitions at a point (metadata only, cached on disk), oldest first."""
    cache = cache or os.path.join(_WORK, "history"); os.makedirs(cache, exist_ok=True)
    p = f"{cache}/{lon:.5f}_{lat:.5f}_{z}.json"
    if os.path.exists(p): return json.load(open(p))
    seen, frames = set(), []
    for r in distinct_releases(lon, lat, z):
        meta = src_date(lon, lat, r["id"], z=min(z, 17)) or {}
        sd = str(meta.get("SRC_DATE") or "")
        key = sd or r["date"]
        if key in seen: continue
        seen.add(key)
        frames.append({"release": r["id"], "rel": r["rel"], "release_date": r["date"],
                       "src_date": f"{sd[:4]}-{sd[4:6]}-{sd[6:]}" if len(sd) == 8 else None,
                       "res": meta.get("SRC_RES"), "provider": meta.get("NICE_DESC")})
    frames.sort(key=lambda f: f["src_date"] or f["release_date"])
    json.dump(frames, open(p, "w"), indent=1)
    return frames

def history(lon, lat, z=18, half_m=110):
    frames = [dict(f) for f in history_meta(lon, lat, z)]
    for f in frames:
        f["img"], f["mpp"] = mosaic(lon, lat, z, f["rel"], half_m)
    return frames
