"""Quantités de matière par pièce (volume, masse, longueur de filament)."""
from __future__ import annotations

import math

import numpy as np

from .schemas import Filament, PartQuantity
from .types import PartMesh, Scene

FILAMENT_DIAMETER_MM = 1.75


def mesh_volume(vertices: np.ndarray, faces: np.ndarray) -> float:
    """Volume (mm3) d'un maillage fermé par somme des volumes signés (valeur absolue)."""
    if len(faces) == 0:
        return 0.0
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


def part_quantity(part: PartMesh, filament: Filament) -> PartQuantity:
    vol = mesh_volume(part.vertices, part.faces)
    section = math.pi * (FILAMENT_DIAMETER_MM / 2) ** 2
    return PartQuantity(
        file=part.file,
        part=part.name,
        filament=part.filament,
        volume_mm3=vol,
        grams=vol / 1000.0 * filament.density,
        meters=vol / section / 1000.0,
    )


def compute_quantities(scene: Scene, filaments: list[Filament]) -> list[PartQuantity]:
    by_code = {f.code: f for f in filaments}
    res = []
    for p in scene.parts:
        if p.filament not in by_code:
            raise ValueError(f"Filament inconnu « {p.filament} » pour la pièce {p.name}")
        res.append(part_quantity(p, by_code[p.filament]))
    return res


def totals(quantities: list[PartQuantity]) -> tuple[float, float]:
    """(grammes totaux, mètres totaux)."""
    return (sum(q.grams for q in quantities), sum(q.meters for q in quantities))
