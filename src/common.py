"""Shared I/O and index helpers. All rasters share one 10 m EPSG:32642 grid."""
import os
import numpy as np
import rasterio

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = os.environ.get("CH2_PACK", os.path.join(ROOT, "data", "uzspace_ch2_new_tashkent_pack"))
OUT = os.path.join(ROOT, "outputs")
WORK = os.path.join(ROOT, "work")          # intermediate rasters, git-ignored
P1, P2 = "2023-08-17", "2025-08-16"
BANDS = ("blue", "green", "red", "nir", "swir1", "swir2")
EPS = 1e-6


def load_stack(tag):
    """Return dict of float32 reflectance bands (NaN = NoData) and the rasterio profile."""
    with rasterio.open(os.path.join(PACK, "02_sentinel2", f"s2_{tag}_10m_6band.tif")) as ds:
        a = ds.read().astype("float32")
        prof = ds.profile
    a[a == 65535] = np.nan
    a /= 10000.0
    return dict(zip(BANDS, a)), prof


def load_scl(tag):
    with rasterio.open(os.path.join(PACK, "02_sentinel2", f"s2_{tag}_scl.tif")) as ds:
        return ds.read(1)


def indices(b):
    """Spectral indices used by the detector. Denominators are guarded against zero."""
    nd = lambda x, y: (x - y) / (x + y + EPS)
    out = {
        "ndvi": nd(b["nir"], b["red"]),                      # vegetation
        "ndbi": nd(b["swir1"], b["nir"]),                    # built-up / bare vs vegetation
        "mndwi": nd(b["green"], b["swir1"]),                 # open water
        "bsi": ((b["swir1"] + b["red"]) - (b["nir"] + b["blue"])) /
               ((b["swir1"] + b["red"]) + (b["nir"] + b["blue"]) + EPS),   # bare soil index
        "bright": (b["blue"] + b["green"] + b["red"] + b["nir"]) / 4.0,     # visible+NIR brightness
        "swir": (b["swir1"] + b["swir2"]) / 2.0,
    }
    return out


def lonlat_to_rc(lon, lat, transform):
    from pyproj import Transformer
    x, y = Transformer.from_crs(4326, 32642, always_xy=True).transform(lon, lat)
    c, r = ~transform * (x, y)
    return int(r), int(c)
