"""Types internes partagés entre modules (dataclasses, pas de logique)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry


@dataclass
class Feature:
    geom: BaseGeometry
    props: dict = field(default_factory=dict)


@dataclass
class CommuneData:
    insee: str
    name: str
    boundary: Polygon  # Lambert 93, mètres
    features: dict[str, list[Feature]]  # layer_id -> features (L93, m)
    center_lonlat: tuple[float, float]
    from_cache: bool = False
    warning: str | None = None  # message à afficher (ex. repli sur l'ancien cache)


@dataclass
class Layers2D:
    boundary: Polygon  # mm, centré en (0,0), Y vers le nord
    scale: float  # mm imprimés par mètre réel
    layers: dict[str, list[Feature]]  # mm ; ordre d'insertion = priorité croissante
    warnings: list[str] = field(default_factory=list)


FileId = Literal["A", "B", "C"]


@dataclass
class PartMesh:
    file: FileId
    name: str
    filament: str
    vertices: np.ndarray  # (n,3) float64, mm
    faces: np.ndarray  # (m,3) int


@dataclass
class Scene:
    parts: list[PartMesh]
    warnings: list[str] = field(default_factory=list)
    rose_target: str | None = None  # "frame" (rose logée dans le cadre A) ou "map" (carte B)
