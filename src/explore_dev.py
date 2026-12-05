"""Look at the 8 development points only: index values on both dates and a before/after contact sheet.
Thresholds are chosen from these points (see README). Validation points are never read here."""
import os, sys, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
from common import PACK, WORK, load_stack, load_scl, indices, lonlat_to_rc

os.makedirs(WORK, exist_ok=True)
b1, prof = load_stack("20230817"); b2, _ = load_stack("20250816")
i1, i2 = indices(b1), indices(b2)
s1, s2 = load_scl("20230817"), load_scl("20250816")
T = prof["transform"]

con = sqlite3.connect(os.path.join(PACK, "04_validation", "dev_examples.gpkg"))
pts = con.execute("select point_id,label,stratum,lon,lat from dev_examples order by point_id").fetchall()

def rgb(b, r, c, h):
    sl = (slice(max(0, r - h), r + h), slice(max(0, c - h), c + h))
    a = np.dstack([b["red"][sl], b["green"][sl], b["blue"][sl]])
    a = np.clip(a / 0.30, 0, 1) ** 0.8
    return Image.fromarray((np.nan_to_num(a) * 255).astype("uint8")).resize((360, 360), Image.NEAREST)

keys = ("ndvi", "ndbi", "bsi", "bright", "mndwi")
print("point   label                " + "  ".join(f"{k}1  {k}2" for k in keys) + "  scl")
sheet = Image.new("RGB", (4 * 730, 2 * 400), (255, 255, 255)); dr = ImageDraw.Draw(sheet)
for n, (pid, label, stratum, lon, lat) in enumerate(pts):
    r, c = lonlat_to_rc(lon, lat, T)
    w = (slice(r - 1, r + 2), slice(c - 1, c + 2))
    vals = "  ".join(f"{np.nanmedian(i1[k][w]):+.2f} {np.nanmedian(i2[k][w]):+.2f}" for k in keys)
    print(f"{pid} {label:20s} {vals}  {s1[r, c]}->{s2[r, c]}  {stratum}")
    x0, y0 = (n % 4) * 730, (n // 4) * 400
    for k, b in enumerate((b1, b2)):
        im = rgb(b, r, c, 60); d2 = ImageDraw.Draw(im); d2.ellipse((172, 172, 188, 188), outline=(255, 255, 0), width=2)
        sheet.paste(im, (x0 + k * 362, y0 + 30))
    dr.text((x0 + 4, y0 + 8), f"{pid} {label} ({stratum})  2023 | 2025, 1.2 km", fill=(0, 0, 0))
sheet.save(os.path.join(WORK, "dev_contact_sheet.png"))
