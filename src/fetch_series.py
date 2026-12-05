"""Download a Sentinel-2 L2A time series (red, NIR, SCL) for the whole pilot grid.

Source: Earth Search STAC (Element 84) -> public COGs on AWS, tile 42TWL. One scene per dekad (10 days):
the candidate with the least cloud/shadow/NoData inside the AOI. Output: work/series/<date>.npz
on exactly the same 10 m EPSG:32642 grid as the data pack.

Usage: python3 fetch_series.py [start] [end]
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor
import numpy as np, requests, rasterio
from rasterio.windows import from_bounds
from common import WORK

STAC = "https://earth-search.aws.element84.com/v1/search"
GDAL_ENV = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2",
                VSI_CACHE="TRUE", GDAL_HTTP_MULTIPLEX="NO", GDAL_NUM_THREADS="2")
UB = (528430.0, 4556570.0, 552020.0, 4578910.0)        # pack grid bounds, EPSG:32642
W, H = 2359, 2234
BBOX = [69.339, 41.159, 69.622, 41.361]
BAD_SCL = (0, 1, 3, 8, 9, 10, 11)                       # nodata, saturated, shadow, clouds, cirrus, snow
OUTDIR = os.path.join(WORK, "series")


def search(start, end, max_cloud=60):
    items, body = [], {"collections": ["sentinel-2-l2a"], "bbox": BBOX, "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
                       "limit": 100, "query": {"eo:cloud_cover": {"lt": max_cloud}, "grid:code": {"eq": "MGRS-42TWL"}}}
    while True:
        for attempt in range(4):
            try:
                r = requests.post(STAC, json=body, timeout=60); r.raise_for_status(); break
            except Exception:
                if attempt == 3: raise
                time.sleep(2 * (attempt + 1))
        d = r.json()
        for f in d["features"]:
            p, a = f["properties"], f["assets"]
            items.append({"id": f["id"], "date": p["datetime"][:10], "cloud": p.get("eo:cloud_cover", 100),
                          "baseline": p.get("s2:processing_baseline", "00.00"),
                          "boa_applied": bool(p.get("earthsearch:boa_offset_applied", False)),
                          "href": {k: a[k]["href"] for k in ("red", "nir", "scl") if k in a}})
        nxt = [l for l in d.get("links", []) if l["rel"] == "next"]
        if not nxt: break
        body = nxt[0]["body"]
    byd = {}
    for i in items:                                      # one item per date: newest processing baseline
        if i["date"] not in byd or i["baseline"] > byd[i["date"]]["baseline"]: byd[i["date"]] = i
    return [byd[d] for d in sorted(byd)]


def read(href, resampling=0):
    for attempt in range(4):
        try:
            with rasterio.Env(**GDAL_ENV):
                with rasterio.open(href) as ds:
                    win = from_bounds(*UB, transform=ds.transform)
                    return ds.read(1, window=win, out_shape=(H, W), boundless=True, fill_value=0)
        except Exception:
            if attempt == 3: raise
            time.sleep(3 * (attempt + 1))


def slot_of(date):
    return date[:7] + "abc"[min(2, (int(date[8:]) - 1) // 10)]          # three slots per month (dekads)


def fetch_slot(cands):
    """Try the least cloudy scenes of one dekad; keep the first that is clean inside the AOI."""
    best = None
    for it in sorted(cands, key=lambda i: i["cloud"])[:3]:
        out = os.path.join(OUTDIR, it["date"] + ".npz")
        if os.path.exists(out): return it["date"], "cached"
        try:
            scl = read(it["href"]["scl"])
        except Exception as e:
            continue
        bad = np.isin(scl, BAD_SCL); frac = float(bad.mean())
        if best is None or frac < best[0]: best = (frac, it, bad)
        if frac < 0.02: break
    if best is None or best[0] > 0.25: return cands[0]["date"][:7], "skipped (cloud/no cover)"
    frac, it, bad = best
    try:
        red, nir = read(it["href"]["red"]), read(it["href"]["nir"])
    except Exception as e:
        return it["date"], f"failed {type(e).__name__}"
    # Processing baseline >= 04.00 stores reflectance with a +1000 offset. Earth Search removes it for most scenes but the
    # metadata flag is not reliable, so the decision is made from the data: with the offset present, valid red DNs sit above ~1000.
    ok = ~bad
    floor = float(np.percentile(red[ok][::97], 1)) if ok.any() else 0.0
    if it["baseline"] >= "04.00" and floor >= 900:
        red = np.clip(red.astype("int32") - 1000, 0, None).astype("uint16"); nir = np.clip(nir.astype("int32") - 1000, 0, None).astype("uint16")
    bad |= (red == 0) & (nir == 0)
    np.savez_compressed(os.path.join(OUTDIR, it["date"] + ".npz"), red=red, nir=nir, bad=bad, id=it["id"], cloud=it["cloud"], red_floor=floor)
    return it["date"], f"ok bad={frac:.3f} red_floor={floor:.0f}"


if __name__ == "__main__":
    start = sys.argv[1] if len(sys.argv) > 1 else "2022-01-01"
    end = sys.argv[2] if len(sys.argv) > 2 else "2026-11-30"
    os.makedirs(OUTDIR, exist_ok=True)
    items = search(start, end)
    slots = {}
    for i in items: slots.setdefault(slot_of(i["date"]), []).append(i)
    print(len(items), "scenes,", len(slots), "dekad slots", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(int(os.environ.get("THREADS", "4"))) as ex:
        for d, msg in ex.map(fetch_slot, [slots[k] for k in sorted(slots)]):
            print(d, msg, f"{time.time() - t0:.0f}s", flush=True)
