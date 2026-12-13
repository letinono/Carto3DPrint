"""Relief : altitudes injectées -> hauteur du dessus du sol en mm.

Les altitudes sont fournies en mètres, à des positions en Lambert 93 (mètres) :
- fonction `elevation_fn(xy: ndarray(n,2)) -> ndarray(n)` ;
- ou grille régulière (`Terrain.from_grid`).
Avant usage, `bind(scale, origin)` relie le repère carte (mm) au L93 ; `fit(region)` ramène
l'altitude minimale de la zone à l'épaisseur du sol.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

ElevationFn = Callable[[np.ndarray], np.ndarray]


class Terrain:
    def __init__(
        self,
        ground_thickness_mm: float,
        elevation_fn: ElevationFn | None = None,
        vertical_exaggeration: float = 1.0,
        scale: float = 1.0,
        origin: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        self.ground_thickness_mm = ground_thickness_mm
        self.elevation_fn = elevation_fn
        self.vertical_exaggeration = vertical_exaggeration
        self.scale = scale  # mm par mètre
        self.origin = origin  # centre de la carte en L93
        self.altitude_min_m = 0.0
        self.max_height_mm = ground_thickness_mm

    # --- constructeurs
    @classmethod
    def flat(cls, ground_thickness_mm: float) -> Terrain:
        return cls(ground_thickness_mm)

    @classmethod
    def from_grid(
        cls, xs_m: np.ndarray, ys_m: np.ndarray, z_m: np.ndarray, *,
        ground_thickness_mm: float, vertical_exaggeration: float = 1.0,
    ) -> Terrain:
        """Grille régulière L93 : `z_m[j, i]` à (xs_m[i], ys_m[j]), interpolation bilinéaire."""
        xs = np.asarray(xs_m, float)
        ys = np.asarray(ys_m, float)
        z = np.asarray(z_m, float)

        def fn(xy: np.ndarray) -> np.ndarray:
            x = np.clip(xy[:, 0], xs[0], xs[-1])
            y = np.clip(xy[:, 1], ys[0], ys[-1])
            i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
            j = np.clip(np.searchsorted(ys, y) - 1, 0, len(ys) - 2)
            tx = (x - xs[i]) / (xs[i + 1] - xs[i])
            ty = (y - ys[j]) / (ys[j + 1] - ys[j])
            return (
                z[j, i] * (1 - tx) * (1 - ty) + z[j, i + 1] * tx * (1 - ty)
                + z[j + 1, i] * (1 - tx) * ty + z[j + 1, i + 1] * tx * ty
            )

        return cls(ground_thickness_mm, fn, vertical_exaggeration)

    # --- état
    @property
    def is_flat(self) -> bool:
        return self.elevation_fn is None

    def bind(self, scale: float, origin: tuple[float, float]) -> Terrain:
        self.scale = scale
        self.origin = origin
        return self

    def _altitudes(self, xy_mm: np.ndarray) -> np.ndarray:
        xy_m = xy_mm / self.scale + np.asarray(self.origin)
        return np.asarray(self.elevation_fn(xy_m), float)  # type: ignore[misc]

    def _to_height(self, alt_m: np.ndarray) -> np.ndarray:
        return (
            self.ground_thickness_mm
            + (alt_m - self.altitude_min_m) * self.scale * self.vertical_exaggeration
        )

    def fit(self, region: BaseGeometry, step_mm: float = 1.0) -> Terrain:
        """Altitude minimale de `region` (mm) -> épaisseur du sol ; mémorise la hauteur max."""
        if self.is_flat:
            return self
        xs, ys, _ = self.sample_grid(region.bounds, step_mm)
        gx, gy = np.meshgrid(xs, ys)
        pts = np.column_stack([gx.ravel(), gy.ravel()])
        inside = shapely.covers(region, shapely.points(pts[:, 0], pts[:, 1]))
        if not inside.any():
            inside[:] = True
        alt = self._altitudes(pts[inside])
        self.altitude_min_m = float(alt.min())
        self.max_height_mm = float(self._to_height(np.array([alt.max()]))[0])
        return self

    # --- lecture
    def height_at(self, xy: np.ndarray) -> np.ndarray:
        """Hauteur du dessus du sol (mm) en des points `xy` (mm), forme (n,2) ou (2,)."""
        pts = np.atleast_2d(np.asarray(xy, float))
        if self.is_flat:
            h = np.full(len(pts), self.ground_thickness_mm)
        else:
            h = self._to_height(self._altitudes(pts))
        return h if np.ndim(xy) > 1 else h[0:1]

    def sample_grid(
        self, bounds: tuple[float, float, float, float], step_mm: float | None = None,
        max_cells: int = 160,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Grille (xs, ys, hauteurs[ny, nx]) couvrant `bounds` ; pas adapté à la taille."""
        minx, miny, maxx, maxy = bounds
        side = max(maxx - minx, maxy - miny)
        step = max(step_mm or 1.0, side / max_cells)
        nx = max(2, int(np.ceil((maxx - minx) / step)) + 1)
        ny = max(2, int(np.ceil((maxy - miny) / step)) + 1)
        xs = np.linspace(minx, maxx, nx)
        ys = np.linspace(miny, maxy, ny)
        gx, gy = np.meshgrid(xs, ys)
        z = self.height_at(np.column_stack([gx.ravel(), gy.ravel()])).reshape(ny, nx)
        return xs, ys, z
