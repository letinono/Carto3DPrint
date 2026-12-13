"""Scènes synthétiques pour les tests d'export."""
from __future__ import annotations

import numpy as np
import trimesh

from cartogen.schemas import DEFAULT_FILAMENTS
from cartogen.types import PartMesh, Scene

FILAMENTS = DEFAULT_FILAMENTS


def box(file, name, filament, size, center) -> PartMesh:
    m = trimesh.creation.box(extents=size)
    m.apply_translation(center)
    return PartMesh(file, name, filament, np.asarray(m.vertices), np.asarray(m.faces))


def cylinder(file, name, filament, radius, height, center, sections=24) -> PartMesh:
    m = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    m.apply_translation(center)
    return PartMesh(file, name, filament, np.asarray(m.vertices), np.asarray(m.faces))


def unwelded(part: PartMesh) -> PartMesh:
    """Même maillage avec sommets dupliqués par triangle (soupe de triangles)."""
    v = part.vertices[part.faces].reshape(-1, 3)
    f = np.arange(len(v)).reshape(-1, 3)
    return PartMesh(part.file, part.name, part.filament, v, f)


def sample_scene() -> Scene:
    return Scene(
        parts=[
            box("A", "cadre/base", "10401", (60, 60, 1), (-10, 5, 0.5)),
            box("A", "cadre/bordure", "10401", (60, 2, 3), (-10, 30, 1.5)),
            box("B", "carte/sol", "10102", (50, 50, 2), (0, 0, 1)),
            unwelded(box("B", "carte/batiments", "11603", (10, 10, 6), (0, 0, 5))),
            box("B", "carte/eau", "30503", (8, 8, 1), (15, 15, 1.5)),
            cylinder("C", "rose/disque", "13103", 10, 1, (-30, -30, 0.5)),
        ]
    )
