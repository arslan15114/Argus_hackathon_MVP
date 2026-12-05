"""Exploration on development points only: how much area do candidate two-date rules flag, and what do
the 8 dev points look like under them? Used to choose thresholds (documented in README)."""
import os, sys, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy import ndimage as ndi
from common import PACK, load_stack, load_scl, indices, lonlat_to_rc, BANDS

b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816")
i1, i2 = indices(b1), indices(b2)
T = prof["transform"]
s1 = np.stack([b1[k] for k in BANDS]); s2 = np.stack([b2[k] for k in BANDS])
dot = (s1 * s2).sum(0) / (np.sqrt((s1 ** 2).sum(0)) * np.sqrt((s2 ** 2).sum(0)) + 1e-9)
sam = np.degrees(np.arccos(np.clip(dot, -1, 1)))            # spectral angle, degrees: shape change, brightness-invariant
dn, db, dd = i2["ndvi"] - i1["ndvi"], i2["bright"] - i1["bright"], i2["ndbi"] - i1["ndbi"]

con = sqlite3.connect(os.path.join(PACK, "04_validation", "dev_examples.gpkg"))
print("point  label                dNDVI  ndvi2  dBright  dNDBI  SAM")
for pid, label, lon, lat in con.execute("select point_id,label,lon,lat from dev_examples order by point_id"):
    r, c = lonlat_to_rc(lon, lat, T); w = (slice(r - 1, r + 2), slice(c - 1, c + 2))
    m = lambda a: float(np.nanmedian(a[w]))
    print(f"{pid} {label:20s} {m(dn):+.2f}  {m(i2['ndvi']):+.2f}  {m(db):+.3f}  {m(dd):+.2f}  {m(sam):5.1f}")

def stats(name, m):
    lab, k = ndi.label(m, structure=np.ones((3, 3))); sizes = np.bincount(lab.ravel())[1:]; keep = sizes[sizes >= 10]
    print(f"{name:55s} share {m.mean() * 100:5.1f}%  sites>=1000m2 {len(keep):5d}  area {keep.sum() / 100:7.0f} ha  largest {keep.max() / 100 if len(keep) else 0:6.0f} ha")

print("SAM percentiles (all pixels):", np.nanpercentile(sam, [50, 75, 90, 95, 99]).round(1))
stats("A: dNDVI<=-0.20 & NDVI2<=0.30", (dn <= -0.20) & (i2["ndvi"] <= 0.30))
stats("A': dNDVI<=-0.20 & NDVI2<=0.25", (dn <= -0.20) & (i2["ndvi"] <= 0.25))
nonveg = (i1["ndvi"] < 0.30) & (i2["ndvi"] < 0.30)
for t in (0.03, 0.04, 0.06):
    stats(f"B: non-veg both & dBright>={t}", nonveg & (db >= t))
for t in (6, 8, 10):
    stats(f"B2: non-veg both & SAM>={t} deg", nonveg & (sam >= t))
stats("B3: non-veg both & dBright>=0.04 & SAM>=6", nonveg & (db >= 0.04) & (sam >= 6))
