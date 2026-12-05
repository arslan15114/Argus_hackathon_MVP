"""Optional extension: outline structures inside a site on the newer sub-metre frame with Segment Anything (ViT-H).

For the 3D site view only. Nothing here changes detection, ranking or status. Footprints are raised 6 m for visibility; height is not measured.
Masks are kept when they are compact and rectangular (roof-like), 60-6000 m2, not soil-coloured, and lie inside the site outline.
Output: app/data/buildings.json  {site_id: [{"c": [[x_east_m, y_north_m], ...], "h": nominal_height_m, "a": area_m2}]}
Usage: python3 buildings_sam.py CHG-0002 [CHG-0005 ...]     (weights: SAM_WEIGHTS or data/models/sam_vit_h.pth)
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2, torch, geopandas as gpd
from PIL import Image
from shapely.geometry import Polygon
from segment_anything import sam_model_registry, SamAutomaticMaskGenerator
from common import ROOT, OUT

APP = os.path.join(ROOT, "app", "data")
WEIGHTS = os.environ.get("SAM_WEIGHTS", os.path.join(ROOT, "data", "models", "sam_vit_h.pth"))

def main(ids):
    hires = json.load(open(os.path.join(APP, "hires.json")))
    gdf = gpd.read_file(os.path.join(OUT, "candidate_sites.gpkg")).set_index("site_id")
    p = os.path.join(APP, "buildings.json"); out = json.load(open(p)) if os.path.exists(p) else {}
    torch.set_num_threads(4)
    sam = sam_model_registry["vit_h"](checkpoint=WEIGHTS); sam.eval()
    gen = SamAutomaticMaskGenerator(sam, points_per_side=28, pred_iou_thresh=0.90, stability_score_thresh=0.93, min_mask_region_area=80)
    for sid in ids:
        hi = hires[sid]; half = hi["half_m"]; mpp = 2 * half / 1024.0
        img = np.asarray(Image.open(os.path.join(APP, "hires", f"{sid}_b.jpg")).convert("RGB"))
        site = gdf.geometry[sid].buffer(8)                                   # tolerance for the 10 m outline
        hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
        keep = []
        for m in gen.generate(img):
            a_m2 = m["area"] * mpp * mpp
            if not (60 <= a_m2 <= 6000): continue
            seg = m["segmentation"].astype("uint8")
            cnts, _ = cv2.findContours(seg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts: continue
            c = max(cnts, key=cv2.contourArea)
            rect = cv2.minAreaRect(c); (w, h) = rect[1]
            if min(w, h) < 5 / mpp: continue                                 # narrower than 5 m: fence, road marking, shadow
            fill = cv2.contourArea(c) / (w * h + 1e-6)
            if fill < 0.80 or max(w, h) / (min(w, h) + 1e-6) > 8: continue   # not a compact rectangle
            box = cv2.boxPoints(rect)
            pts = [[float((x - 512) * mpp), float((512 - y) * mpp)] for x, y in box]            # metres east / north of the frame centre
            poly = Polygon([(hi["cx"] + x, hi["cy"] + y) for x, y in pts])
            if poly.intersection(site).area < 0.6 * poly.area: continue
            val = float(hsv[..., 2][seg > 0].mean()); sat = float(hsv[..., 1][seg > 0].mean()); hue = float(np.median(hsv[..., 0][seg > 0]))
            if val < 95: continue                                            # dark masks are mostly shadows or water
            if sat > 60 and 5 <= hue <= 35: continue                         # saturated tan/ochre rectangle = bare ground or a pit, not a roof
            keep.append({"c": [[round(x, 1), round(y, 1)] for x, y in pts], "a": round(a_m2), "v": round(val), "s": round(sat), "hue": round(hue), "iou": round(float(m["predicted_iou"]), 3)})
        # drop boxes nested in a larger kept box
        keep.sort(key=lambda b: -b["a"]); final = []
        for b in keep:
            pb = Polygon(b["c"])
            if any(Polygon(o["c"]).intersection(pb).area > 0.6 * pb.area for o in final): continue
            b["h"] = 6.0                                                      # footprints are raised 6 m for visibility; height is not measured
            final.append(b)
        out[sid] = final
        print(sid, "masks kept", len(final), flush=True)
        json.dump(out, open(p, "w"), separators=(",", ":"))

if __name__ == "__main__":
    main(sys.argv[1:])
