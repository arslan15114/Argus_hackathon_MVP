"""Per-pixel time-series features on the pack grid (the "hundred eyes" layer).

For every growing season (March-October) of 2022..2026:
  peak[y]  second-largest valid NDVI of the season  (robust seasonal maximum: did anything grow here?)
  brt[y]   median (red+NIR)/2 over June-September  (stable summer brightness, less sensitive to one wet/hazy day)
Saved to work/features.npz as float32 arrays (NaN where fewer than 3 valid observations).
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import WORK

YEARS = (2022, 2023, 2024, 2025, 2026)

def run():
    meta = json.load(open(os.path.join(WORK, "dates.json"))); dates = [m["date"] for m in meta]
    ndvi = np.load(os.path.join(WORK, "ndvi.npy"), mmap_mode="r"); brt = np.load(os.path.join(WORK, "brt.npy"), mmap_mode="r")
    T, H, W = ndvi.shape
    out = {}
    for y in YEARS:
        season = [t for t, d in enumerate(dates) if d[:4] == str(y) and "03" <= d[5:7] <= "10"]
        summer = [t for t, d in enumerate(dates) if d[:4] == str(y) and "06" <= d[5:7] <= "09"]
        peak = np.full((H, W), np.nan, "float32"); med = np.full((H, W), np.nan, "float32")
        for r0 in range(0, H, 256):
            sl = slice(r0, min(H, r0 + 256))
            a = ndvi[season, sl, :]                                   # (n, rows, W) int16, -32768 masked
            n = (a != -32768).sum(0)
            top2 = np.partition(a, a.shape[0] - 2, axis=0)[a.shape[0] - 2].astype("float32") / 10000
            top2[n < 3] = np.nan; peak[sl] = top2
            b = brt[summer, sl, :].astype("float32"); b[b == 0] = np.nan
            with np.errstate(all="ignore"):
                m = np.nanmedian(b, axis=0) / 10000
            m[(~np.isnan(b)).sum(0) < 3] = np.nan; med[sl] = m
        out[f"peak{y}"], out[f"brt{y}"] = peak, med
        print(y, "season scenes", len(season), "summer scenes", len(summer), "peak mean %.3f" % np.nanmean(peak), flush=True)
    np.savez(os.path.join(WORK, "features.npz"), **out)

if __name__ == "__main__":
    run()
