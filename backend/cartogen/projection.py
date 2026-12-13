"""Projections WGS84 (lon, lat) <-> Lambert 93 (EPSG:2154), ordre x/y toujours (lon, lat)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from pyproj import Transformer


@lru_cache(maxsize=2)
def _transformer(direction: str) -> Transformer:
    if direction == "to_l93":
        return Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
    return Transformer.from_crs("EPSG:2154", "EPSG:4326", always_xy=True)


def _convert(direction: str, pts) -> np.ndarray:
    arr = np.asarray(pts, dtype=float)
    if arr.shape[-1] != 2:
        raise ValueError("attendu : tableau (..., 2)")
    flat = arr.reshape(-1, 2)
    if len(flat) == 0:
        return arr.copy()
    x, y = _transformer(direction).transform(flat[:, 0], flat[:, 1])
    return np.column_stack([x, y]).reshape(arr.shape)


def to_l93(lonlat) -> np.ndarray:
    """(lon, lat) en degrés -> (x, y) Lambert 93 en mètres. Entrée (..., 2)."""
    return _convert("to_l93", lonlat)


def to_lonlat(xy) -> np.ndarray:
    """(x, y) Lambert 93 en mètres -> (lon, lat) en degrés. Entrée (..., 2)."""
    return _convert("to_lonlat", xy)
