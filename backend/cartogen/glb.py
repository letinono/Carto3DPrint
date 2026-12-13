"""Export GLB de l'assemblage (cadre + carte + rose en position d'impression)."""
from __future__ import annotations

import numpy as np
import trimesh

from .schemas import Filament
from .types import PartMesh, Scene

# Repère Z-up (impression, mm) -> Y-up (glTF) : (x, y, z) -> (x, z, -y)
_ZUP_TO_YUP = np.array(
    [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float64
)


def glb_node_name(part: PartMesh) -> str:
    """Nom stable du nœud GLB d'une pièce (PartInfo.glb_node)."""
    return f"{part.file}/{part.name}"


def hex_to_rgba(color: str) -> list[int]:
    c = color.lstrip("#")
    return [int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255]


def scene_to_glb(scene: Scene, filaments: list[Filament]) -> bytes:
    colors = {f.code: f.color for f in filaments}
    tscene = trimesh.Scene()
    for p in scene.parts:
        if len(p.faces) == 0:
            continue
        mesh = trimesh.Trimesh(
            vertices=np.asarray(p.vertices, dtype=np.float64),
            faces=np.asarray(p.faces, dtype=np.int64),
            process=False,
        )
        rgba = hex_to_rgba(colors.get(p.filament, "#CCCCCC"))
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                name=f"filament_{p.filament}",
                baseColorFactor=rgba,
                metallicFactor=0.0,
                roughnessFactor=0.8,
            )
        )
        name = glb_node_name(p)
        tscene.add_geometry(mesh, node_name=name, geom_name=name, transform=_ZUP_TO_YUP)
    return bytes(tscene.export(file_type="glb"))
