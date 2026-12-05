"""Optional extension: outline structures inside a site on the newest sub-metre frame with Segment Anything (ViT-H).

For the 3D site view only. Nothing here changes detection, ranking or status.
A mask is kept when it is roof-like: 60-6000 m2, compact, not soil-coloured, inside the site outline.
Its outline is regularised: near-rectangular masks become rotated rectangles, other shapes are simplified and their
edges snapped to the dominant direction of the roof (L- and U-shaped blocks keep their shape).
Height is NOT measured. If work/storeys.json exists (an AI estimate of the typical number of storeys per site, read from
the imagery), height = storeys x 3.2 m; otherwise footprints are raised 6 m for visibility.

Output: app/data/buildings.json  {site_id: {"src": "storeys-estimate" | "nominal", "storeys": n, "items": [{"c": [[x_east_m, y_north_m], ...], "h": m, "a": m2}]}}
Usage: python3 buildings_sam.py CHG-0002 [CHG-0005 ...]     (weights: SAM_WEIGHTS or data/models/sam_vit_h.pth)
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2, torch, geopandas as gpd
from PIL import Image
from shapely.geometry import Polygon
from segment_anything import sam_model_registry, SamAutomaticMaskGenerator
from common import ROOT, OUT, WORK

APP = os.path.join(ROOT, "app", "data")
WEIGHTS = os.environ.get("SAM_WEIGHTS", os.path.join(ROOT, "data", "models", "sam_vit_h.pth"))


def _isect(axis, c, p, r, fb):
    d = r - p
    k = 1 if axis == "h" else 0
    if abs(d[k]) < 1e-6: return fb
    t = (c - p[k]) / d[k]; v = p + t * d
    return v if np.linalg.norm(v - fb) < 40 else fb

def snap(poly, angle_deg, ppm, tol=18):
    """Snap edges that are near the dominant direction (or perpendicular to it) exactly onto it."""
    a = np.deg2rad(angle_deg); R = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    q = poly @ R.T; n = len(q); lines = []
    for i in range(n):
        p, r = q[i], q[(i + 1) % n]; d = r - p; ang = np.degrees(np.arctan2(d[1], d[0])) % 180
        if min(ang, 180 - ang) < tol: lines.append(("h", (p[1] + r[1]) / 2, p, r))
        elif abs(ang - 90) < tol: lines.append(("v", (p[0] + r[0]) / 2, p, r))
        else: lines.append(("f", None, p, r))
    out = []
    for i in range(n):
        A, B = lines[i - 1], lines[i]; v = q[i].copy()
        if A[0] == "h" and B[0] == "v": v = np.array([B[1], A[1]])
        elif A[0] == "v" and B[0] == "h": v = np.array([A[1], B[1]])
        elif A[0] in "hv" and B[0] == "f": v = _isect(A[0], A[1], B[2], B[3], v)
        elif A[0] == "f" and B[0] in "hv": v = _isect(B[0], B[1], A[2], A[3], v)
        elif A[0] == B[0] == "h": v = np.array([v[0], (A[1] + B[1]) / 2])
        elif A[0] == B[0] == "v": v = np.array([(A[1] + B[1]) / 2, v[1]])
        out.append(v)
    out = np.array(out)
    keep = [i for i in range(len(out)) if np.linalg.norm(out[i] - out[i - 1]) > 1.5 * ppm]
    return out[keep] @ R if len(keep) >= 4 else None

def footprint(seg, mpp):
    """Mask -> regularised polygon in image pixels (float array N x 2), or None."""
    ppm = 1.0 / mpp
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(cv2.morphologyEx(seg, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnts: return None, 0, None
    c = max(cnts, key=cv2.contourArea); area = cv2.contourArea(c)
    rect = cv2.minAreaRect(c); (w, h) = rect[1]; rarea = w * h + 1e-6
    if min(w, h) < 5 * ppm or max(w, h) / (min(w, h) + 1e-6) > 8: return None, 0, None      # fence, road marking, shadow strip
    fill = area / rarea
    if fill >= 0.86:
        box = cv2.boxPoints(rect).astype(float); s = np.sqrt(area / rarea); cen = box.mean(0)
        return cen + (box - cen) * (0.5 + 0.5 * s), area, fill
    if fill < 0.62: return None, 0, None                                                     # ragged blob, not a roof
    simp = cv2.approxPolyDP(c, 1.3 * ppm, True)[:, 0, :].astype(float)
    if len(simp) < 4 or len(simp) > 14: return None, 0, None
    poly = snap(simp, rect[2], ppm)
    if poly is None or not Polygon(poly).is_valid: return None, 0, None
    return poly, area, fill


def main(ids):
    hires = json.load(open(os.path.join(APP, "hires.json")))
    gdf = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg")).set_index("site_id")
    sp = os.path.join(WORK, "storeys.json"); storeys = json.load(open(sp)) if os.path.exists(sp) else {}
    p = os.path.join(APP, "buildings.json"); out = json.load(open(p)) if os.path.exists(p) else {}
    out = {k: v for k, v in out.items() if isinstance(v, dict)}
    torch.set_num_threads(4)
    sam = sam_model_registry["vit_h"](checkpoint=WEIGHTS); sam.eval()
    gen = SamAutomaticMaskGenerator(sam, points_per_side=28, pred_iou_thresh=0.90, stability_score_thresh=0.93, min_mask_region_area=80)
    for sid in ids:
        hi = hires[sid]; half = hi["half_m"]; mpp = 2 * half / 1024.0
        img = np.asarray(Image.open(os.path.join(APP, "hires", f"{sid}_{hi['b']}.jpg")).convert("RGB"))
        site = gdf.geometry[sid].buffer(8)                                   # tolerance for the 10 m outline
        hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
        keep = []
        for m in gen.generate(img):
            a_m2 = m["area"] * mpp * mpp
            if not (60 <= a_m2 <= 6000): continue
            seg = m["segmentation"].astype("uint8")
            poly, area, fill = footprint(seg, mpp)
            if poly is None: continue
            pts = [[float((x - 512) * mpp), float((512 - y) * mpp)] for x, y in poly]            # metres east / north of the frame centre
            pg = Polygon([(hi["cx"] + x, hi["cy"] + y) for x, y in pts])
            if not pg.is_valid or pg.intersection(site).area < 0.6 * pg.area: continue
            val = float(hsv[..., 2][seg > 0].mean()); sat = float(hsv[..., 1][seg > 0].mean()); hue = float(np.median(hsv[..., 0][seg > 0]))
            if val < 95: continue                                            # dark masks are mostly shadows or water
            if sat > 60 and 5 <= hue <= 35: continue                         # saturated tan/ochre shape = bare ground or a pit, not a roof
            keep.append({"c": [[round(x, 1), round(y, 1)] for x, y in pts], "a": round(pg.area), "iou": round(float(m["predicted_iou"]), 3)})
        keep.sort(key=lambda b: -b["a"]); final = []
        for b in keep:                                                       # drop shapes nested in a larger kept shape
            pb = Polygon(b["c"])
            if any(Polygon(o["c"]).intersection(pb).area > 0.6 * pb.area for o in final): continue
            final.append(b)
        st = storeys.get(sid, {}).get("storeys")
        h = 6.0 if st is None else (1.0 if st == 0 else round(st * 3.2, 1))
        for b in final: b["h"] = h
        out[sid] = {"src": "nominal" if st is None else "storeys-estimate", "storeys": st, "what": storeys.get(sid, {}).get("what"), "items": final}
        print(sid, "footprints", len(final), "storeys", st, flush=True)
        json.dump(out, open(p, "w"), separators=(",", ":"))

if __name__ == "__main__":
    main(sys.argv[1:])
