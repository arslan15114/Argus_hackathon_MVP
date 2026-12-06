"""How a site outline appears, shown on one site, and how stable the outlines are.

  docs/boundary_steps.png        eight panels for one site: the two images, the two tests, the pixels, the polygon
  outputs/boundary_stability.csv what happens to the confirmed area when each threshold is moved

Usage: python3 src/explain_boundary.py [SITE_ID=CHG-0002]     (needs the data pack and work/features.npz)
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, geopandas as gpd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from PIL import Image
from rasterio import features
from scipy import ndimage as ndi
from common import ROOT, PACK, OUT, WORK, BANDS, load_stack, load_scl, indices
from detect import PRM, BAD_SCL

SITE = sys.argv[1] if len(sys.argv) > 1 else "CHG-0002"
EIGHT = np.ones((3, 3), int)

b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816"); i1, i2 = indices(b1), indices(b2)
T = prof["transform"]; H, W = prof["height"], prof["width"]
aoi = gpd.read_file(os.path.join(PACK, "01_aoi", "pilot_boundary.gpkg"))
inside = features.geometry_mask(aoi.geometry, (H, W), T, invert=True)
s1, s2 = load_scl("20230817"), load_scl("20250816")
valid = inside & ~np.isin(s1, BAD_SCL) & ~np.isin(s2, BAD_SCL) & ~((s1 == 6) & (s2 == 6)) & np.isfinite(i1["ndvi"]) & np.isfinite(i2["ndvi"])
a1 = np.stack([b1[k] for k in BANDS]); a2 = np.stack([b2[k] for k in BANDS])
sam = np.degrees(np.arccos(np.clip((a1 * a2).sum(0) / (np.sqrt((a1 ** 2).sum(0)) * np.sqrt((a2 ** 2).sum(0)) + 1e-9), -1, 1)))
f = np.load(os.path.join(WORK, "features.npz")); pre = np.fmax(f["peak2022"], f["peak2023"]); post = f["peak2026"]


def sites(p):
    """Confirmed-site pixels for a set of thresholds (steps 1 to 3 of the method)."""
    two = valid & (sam >= p["sam_min_deg"]) & (i2["ndvi"] <= p["ndvi_p2_max"])
    conf = (pre >= p["peak_pre_min"]) & (post <= p["peak_post_max"]) & (pre - post >= p["peak_drop_min"])
    lab, _ = ndi.label(two & conf, structure=EIGHT); size = np.bincount(lab.ravel()); keep = size >= p["mmu_px"]; keep[0] = False
    return keep[lab], two, conf


base, two0, conf0 = sites(PRM)

# ---- 1. stability: move one threshold at a time
rows = []
for key, vals in (("sam_min_deg", (5.0, 7.0)), ("ndvi_p2_max", (0.25, 0.35)), ("peak_pre_min", (0.40, 0.50)), ("peak_post_max", (0.30, 0.40)), ("peak_drop_min", (0.20, 0.30))):
    for v in vals:
        m, _, _ = sites(dict(PRM, **{key: v}))
        rows.append(dict(threshold=key, value=v, baseline=PRM[key], area_ha=round(m.sum() / 100, 1), change_pct=round(100 * (m.sum() - base.sum()) / base.sum(), 1),
                         overlap_iou=round(float((m & base).sum() / (m | base).sum()), 3)))
st = pd.DataFrame(rows); st.to_csv(os.path.join(OUT, "boundary_stability.csv"), index=False)
print("baseline confirmed area, ha:", round(base.sum() / 100, 1)); print(st.to_string(index=False))

# ---- 2. how much of a site is edge pixels (a pixel with a 4-neighbour outside the site)
lab, n = ndi.label(base, structure=EIGHT); size = np.bincount(lab.ravel())
edge = base & ~ndi.binary_erosion(base, structure=ndi.generate_binary_structure(2, 1))
esize = np.bincount(lab[edge], minlength=n + 1)
bins = [(10, 50, "0.1-0.5 ha"), (50, 200, "0.5-2 ha"), (200, 1000, "2-10 ha"), (1000, 10 ** 9, "over 10 ha")]
print("\nshare of a site that is edge pixels (median by size):")
for lo, hi, name in bins:
    k = (size >= lo) & (size < hi); k[0] = False
    print(f"  {name:11s} sites {int(k.sum()):5d}   edge share {100 * np.median(esize[k] / size[k]):.0f}%")

# ---- 3. the picture for one site
g = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg")); row = g[g.site_id == SITE].iloc[0]
minx, miny, maxx, maxy = row.geometry.bounds; pad = 180
c0, r1 = ~T * (minx - pad, miny - pad); c1, r0 = ~T * (maxx + pad, maxy + pad); r0, r1, c0, c1 = int(r0), int(r1) + 1, int(c0), int(c1) + 1
sl = (slice(r0, r1), slice(c0, c1)); x0, y1 = T * (c0, r0); x1, y0 = T * (c1, r1); ext = (x0, x1, y0, y1)
rgb = lambda b: np.clip(np.dstack([b["red"][sl], b["green"][sl], b["blue"][sl]]) / 0.28, 0, 1) ** 0.85
site_mask = features.geometry_mask([row.geometry], (H, W), T, invert=True)[sl]
veg = ListedColormap(plt.cm.YlGn(np.linspace(0.05, 0.95, 256)))
fig, ax = plt.subplots(2, 4, figsize=(19, 10.2), dpi=110); ax = ax.ravel()
def panel(k, title, img=None, **kw):
    a = ax[k]; im = None
    if img is not None: im = a.imshow(img, extent=ext, interpolation="nearest", **kw)
    a.set_title(title, fontsize=12.5, loc="left", fontweight="bold"); a.set_xticks([]); a.set_yticks([]); return a, im
def outline(a, m, color, lw=1.6):
    a.contour(np.flipud(m.astype(float)), levels=[0.5], colors=[color], linewidths=lw, extent=ext)
panel(0, "1. Снимок 17 августа 2023", rgb(b1)); panel(1, "2. Снимок 16 августа 2025", rgb(b2))
a, im = panel(2, "3. Спектральный угол между датами, °", sam[sl], cmap="magma", vmin=0, vmax=30); outline(a, sam[sl] >= PRM["sam_min_deg"], "#00e5ff", 1.0)
plt.colorbar(im, ax=a, fraction=0.046, pad=0.02); a.set_xlabel("голубая линия: угол ≥ 6°", fontsize=10.5)
a, im = panel(3, "4. Шаг 1: изменилось и голо в 2025", i2["ndvi"][sl], cmap=veg, vmin=0, vmax=0.9); outline(a, two0[sl], "#d2452f", 1.3)
plt.colorbar(im, ax=a, fraction=0.046, pad=0.02); a.set_xlabel("фон: зелень (NDVI) в 2025; красная линия: прошло шаг 1", fontsize=10.5)
a, im = panel(4, "5. Пик зелени до изменения (2022–2023)", pre[sl], cmap=veg, vmin=0, vmax=0.9); outline(a, pre[sl] >= PRM["peak_pre_min"], "#14245c", 1.0)
plt.colorbar(im, ax=a, fraction=0.046, pad=0.02); a.set_xlabel("синяя линия: пик ≥ 0,45, земля была зелёной", fontsize=10.5)
a, im = panel(5, "6. Пик зелени в 2026", post[sl], cmap=veg, vmin=0, vmax=0.9); outline(a, post[sl] <= PRM["peak_post_max"], "#14245c", 1.0)
plt.colorbar(im, ax=a, fraction=0.046, pad=0.02); a.set_xlabel("синяя линия: пик ≤ 0,35, зелень не вернулась", fontsize=10.5)
shown = np.zeros(site_mask.shape + (4,)); shown[two0[sl] & ~base[sl]] = (0.96, 0.72, 0.06, 0.55); shown[base[sl]] = (0.0, 0.9, 1.0, 0.75)
a, _ = panel(6, "7. Пиксели, прошедшие оба шага", rgb(b2)); a.imshow(shown, extent=ext, interpolation="nearest"); outline(a, site_mask, "#14245c", 1.8)
a.set_xlabel("голубые: подтверждены; жёлтые: только шаг 1", fontsize=10.5)
hi = json.load(open(os.path.join(ROOT, "app", "data", "hires.json"))).get(SITE)
if hi:
    im = Image.open(os.path.join(ROOT, "app", "data", "hires", f"{SITE}_{hi['b']}.jpg"))
    a, _ = panel(7, f"8. Граница на резком снимке ({hi['frames'][hi['b']]['date']})")
    a.imshow(im, extent=(hi["cx"] - hi["half_m"], hi["cx"] + hi["half_m"], hi["cy"] - hi["half_m"], hi["cy"] + hi["half_m"]))
    gpd.GeoSeries([row.geometry]).boundary.plot(ax=a, color="#00e5ff", linewidth=1.8); a.set_xlim(ext[0], ext[1]); a.set_ylim(ext[2], ext[3]); a.set_ylabel(""); a.set_xticks([]); a.set_yticks([])
    a.set_xlabel("та же граница, ступеньки по 10 м", fontsize=10.5)
fig.suptitle(f"Как появляется граница участка {SITE} ({row.area_m2 / 1e4:.1f} га). Один квадратик на панелях 3–7 = 10 × 10 м на земле.", fontsize=14.5, x=0.012, ha="left", fontweight="bold")
fig.tight_layout(rect=(0, 0, 1, 0.955)); fig.savefig(os.path.join(ROOT, "docs", "boundary_steps.png")); print("\nfigure: docs/boundary_steps.png")
