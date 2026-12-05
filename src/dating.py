"""Onset dating: when did the vegetation signal of a pixel drop for good?

Two-segment mean-shift model on the NDVI series of each pixel: the split that maximises the
between-segment variance  n1*n2/(n1+n2) * (mean_before - mean_after)^2  is the change point.
Vectorised over pixels; masked observations (cloud, shadow) are ignored.
"""
import numpy as np


def onset_index(v, min_seg=4):
    """v: (N, T) float32 NDVI with NaN for masked. Returns (k, gain, mean_before, mean_after) per pixel,
    where the change lies between observation k and k+1."""
    ok = ~np.isnan(v)
    x = np.where(ok, v, 0.0).astype("float64")
    cs, cn = np.cumsum(x, 1), np.cumsum(ok, 1).astype("float64")
    tot, n = cs[:, -1:], cn[:, -1:]
    n1, n2 = cn[:, :-1], n - cn[:, :-1]
    with np.errstate(all="ignore"):
        m1, m2 = cs[:, :-1] / n1, (tot - cs[:, :-1]) / n2
        gain = n1 * n2 / (n1 + n2) * (m1 - m2) ** 2
    gain[(n1 < min_seg) | (n2 < min_seg) | (m1 <= m2)] = -1.0          # only drops (before > after)
    k = np.argmax(gain, 1); i = np.arange(v.shape[0])
    return k, gain[i, k], m1[i, k], m2[i, k]
