"""Stack the downloaded scenes into two memory-mapped cubes on the pack grid:
work/ndvi.npy  int16  (T, H, W)  NDVI * 10000, -32768 = masked (cloud, shadow, NoData)
work/brt.npy   uint16 (T, H, W)  (red + NIR) / 2, raw DN (reflectance * 10000), 0 = masked
work/dates.json                  acquisition dates and scene ids
"""
import os, sys, json, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import WORK

def usable(f):
    """Quality gate: in a clean scene the darkest valid pixels (water, shadow, dense canopy) have red reflectance well below 0.09.
    A scene whose 0.5th percentile of red is higher is hazy or radiometrically off and is left out."""
    z = np.load(f); red = z["red"][~z["bad"]][::97]
    return red.size > 0 and float(np.percentile(red, 0.5)) < 900

allf = sorted(glob.glob(os.path.join(WORK, "series", "*.npz")))
files = [f for f in allf if usable(f)]
print("dropped by quality gate:", [os.path.basename(f)[:10] for f in allf if f not in files])
T, H, W = len(files), 2234, 2359
ndvi = np.lib.format.open_memmap(os.path.join(WORK, "ndvi.npy"), mode="w+", dtype="int16", shape=(T, H, W))
brt = np.lib.format.open_memmap(os.path.join(WORK, "brt.npy"), mode="w+", dtype="uint16", shape=(T, H, W))
meta = []
for t, f in enumerate(files):
    z = np.load(f)
    red, nir, bad = z["red"].astype("float32"), z["nir"].astype("float32"), z["bad"]
    v = (nir - red) / (nir + red + 1e-6)
    bad = bad | (red <= 0) | (v > 0.97)                 # zero red or NDVI above 0.97 is not a land surface: residual shadow / haze artefact
    v = np.clip(v * 10000, -10000, 10000).astype("int16"); v[bad] = -32768
    b = ((red + nir) / 2).astype("uint16"); b[bad] = 0
    ndvi[t], brt[t] = v, b
    meta.append({"date": os.path.basename(f)[:10], "id": str(z["id"]), "bad_share": round(float(bad.mean()), 4)})
ndvi.flush(); brt.flush()
json.dump(meta, open(os.path.join(WORK, "dates.json"), "w"), indent=0)
print(T, "scenes", meta[0]["date"], "->", meta[-1]["date"])
