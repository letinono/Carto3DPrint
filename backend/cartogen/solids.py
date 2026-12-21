"""Solides 3D (manifold3d) : fichiers A (cadre), B (carte) et C (rose).

Conventions : mm, Z min = 0 par fichier. Chaque couche est découpée dans le sol par une
poche (érodée de OVERLAP_MM) et remplie par une pièce qui déborde de OVERLAP_MM latéralement
et en Z (recouvrement garanti entre filaments). Les pièces de même filament sont fusionnées.
"""
from __future__ import annotations

import numpy as np
from manifold3d import CrossSection, Manifold, Mesh64, OpType
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .geometry2d import (
    ARC_SEGMENTS,
    BUILDING_LAYER,
    HIGHLIGHT_LAYER,
    build_layers_2d,
    ground_footprint,
    map_frame,
    polygons_of,
    round_to_layer,
)
from .relief import Terrain
from .rose import RosePlacement, apply_rose_zone, place_rose, rose_clears_map, rose_footprint
from .schemas import LayerSetting, Settings
from .types import CommuneData, Feature, Layers2D, PartMesh, Scene

OVERLAP_MM = 0.05  # recouvrement latéral et en Z entre pièces de filaments différents
WALL_MM = 2.0  # largeur de la bordure du cadre
PETG_MIN_DEPTH_MM = 0.6  # encastrement mini d'un PETG sur du PLA
SIMPLIFY_MM = 0.003
OPEN = 1.0  # dépassement au-dessus du sol pour les découpes (poches ouvertes)


class GeometryError(RuntimeError):
    """Maillage invalide lors de la construction des solides (le contrôle non manifold est
    fait une seule fois, sur les maillages exportés, dans `pipeline.generate`)."""


# ----------------------------------------------------------------------- utilitaires


def cross_section(geom: BaseGeometry | None) -> CrossSection:
    """CrossSection manifold3d depuis un polygone shapely (extérieurs CCW, trous CW)."""
    contours = []
    if geom is not None and not geom.is_empty:
        # Sépare de 4 µm les polygones qui ne se touchent qu'en un point : sinon le solide a des
        # sommets doubles et la soudure du 3MF crée des arêtes non manifold.
        geom = geom.buffer(-0.006, join_style="mitre", mitre_limit=3).buffer(
            0.004, join_style="mitre", mitre_limit=3)
    for p in polygons_of(geom):
        p = orient(p, 1.0)
        contours.append(np.asarray(p.exterior.coords)[:-1])
        contours.extend(np.asarray(r.coords)[:-1] for r in p.interiors)
    return CrossSection(contours) if contours else CrossSection()


def _heightfield(xs: np.ndarray, ys: np.ndarray, top: np.ndarray) -> Manifold:
    """Solide fermé : dessus = `top[j, i]`, dessous plan z=0, sur la grille (xs, ys)."""
    nx, ny = len(xs), len(ys)
    gx, gy = np.meshgrid(xs, ys)
    n = nx * ny
    v = np.zeros((2 * n, 3))
    v[:n, 0] = v[n:, 0] = gx.ravel()
    v[:n, 1] = v[n:, 1] = gy.ravel()
    v[:n, 2] = top.ravel()
    idx = np.arange(n).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    tris = [np.column_stack([a, b, c]), np.column_stack([a, c, d]),
            np.column_stack([a + n, c + n, b + n]), np.column_stack([a + n, d + n, c + n])]
    loop = np.concatenate([
        idx[0, :-1], idx[:-1, -1], idx[-1, :0:-1], idx[:0:-1, 0],
    ])
    nxt = np.roll(loop, -1)
    tris.append(np.column_stack([loop + n, nxt + n, nxt]))
    tris.append(np.column_stack([loop + n, nxt, loop]))
    mesh = Mesh64(v, np.concatenate(tris).astype(np.uint64))
    return Manifold(mesh)


class _Builder:
    """Bandes de matière repérées par rapport au dessus du sol (plat ou relief)."""

    def __init__(self, terrain: Terrain, footprint: BaseGeometry) -> None:
        self.t = terrain
        self.flat = terrain.is_flat
        self.base = terrain.ground_thickness_mm
        self._slabs: dict[float, Manifold] = {}
        if not self.flat:
            minx, miny, maxx, maxy = footprint.bounds
            self._grid = terrain.sample_grid((minx - 1, miny - 1, maxx + 1, maxy + 1))

    def _slab(self, dz: float) -> Manifold:
        key = round(dz, 4)
        if key not in self._slabs:
            xs, ys, z = self._grid
            self._slabs[key] = _heightfield(xs, ys, np.maximum(z + dz, 0.01))
        return self._slabs[key]

    def band(self, geom: BaseGeometry, lo: float, hi: float) -> Manifold:
        """Matière sur l'empreinte `geom`, de (dessus du sol + lo) à (dessus du sol + hi)."""
        cs = cross_section(geom)
        if cs.is_empty() or hi <= lo:
            return Manifold()
        if self.flat:
            return Manifold.extrude(cs, hi - lo).translate((0.0, 0.0, self.base + lo))
        prism = Manifold.extrude(cs, self.t.max_height_mm + hi + 2.0)
        out = prism ^ self._slab(hi)  # intersection
        return out - self._slab(lo)

    def solid(self, geom: BaseGeometry, hi: float) -> Manifold:
        """Matière de z = 0 jusqu'à (dessus du sol + hi)."""
        cs = cross_section(geom)
        if cs.is_empty():
            return Manifold()
        if self.flat:
            return Manifold.extrude(cs, self.base + hi)
        return Manifold.extrude(cs, self.t.max_height_mm + hi + 2.0) ^ self._slab(hi)

    def column(self, geom: BaseGeometry, z0: float, z1: float) -> Manifold:
        """Prisme à cotes absolues."""
        cs = cross_section(geom)
        if cs.is_empty() or z1 <= z0:
            return Manifold()
        return Manifold.extrude(cs, z1 - z0).translate((0.0, 0.0, z0))


def _union(items: list[Manifold]) -> Manifold:
    items = [m for m in items if not m.is_empty()]
    if not items:
        return Manifold()
    return Manifold.batch_boolean(items, OpType.Add) if len(items) > 1 else items[0]


def _subtract(base: Manifold, cuts: list[Manifold]) -> Manifold:
    cuts = [c for c in cuts if not c.is_empty()]
    return Manifold.batch_boolean([base, *cuts], OpType.Subtract) if cuts else base


def _to_part(file: str, name: str, filament: str, m: Manifold) -> PartMesh | None:
    if m.is_empty():
        return None
    m = m.simplify(SIMPLIFY_MM)
    mesh = m.to_mesh64()
    v = np.array(mesh.vert_properties[:, :3], dtype=np.float64)
    f = np.array(mesh.tri_verts, dtype=np.int64)
    if len(f) == 0:
        return None
    return PartMesh(file, name, filament, v, f)  # type: ignore[arg-type]


def _shift_z(parts: list[PartMesh]) -> None:
    """Z min = 0 par fichier."""
    for file in {p.file for p in parts}:
        group = [p for p in parts if p.file == file]
        zmin = min(float(p.vertices[:, 2].min()) for p in group)
        if abs(zmin) > 1e-9:
            for p in group:
                p.vertices = p.vertices - np.array([0.0, 0.0, zmin])


# ------------------------------------------------------------------------ scène


def frame_inner(
    layers_ground: BaseGeometry, settings: Settings, rose_box: BaseGeometry | None = None
) -> BaseGeometry:
    """Intérieur du cadre (sans la bordure) : sol de la carte (+ zone de la rose logée dans le
    cadre), ou leur rectangle englobant si le cadre n'est pas en mode économie de matière."""
    inner = layers_ground if rose_box is None else unary_union([layers_ground, rose_box])
    return inner if settings.frame.minimal_material else box(*inner.bounds)


def frame_outline(
    layers_ground: BaseGeometry, settings: Settings, rose_box: BaseGeometry | None = None
) -> BaseGeometry | None:
    """Contour extérieur du cadre (A), ou None si cadre désactivé.

    `rose_box` : zone de la rose quand elle est logée dans le cadre (le cadre l'englobe)."""
    f = settings.frame
    if not f.enabled:
        return None
    inner = frame_inner(layers_ground, settings, rose_box)
    if f.minimal_material:
        return inner.buffer(f.clearance_mm + WALL_MM)
    return inner.buffer(WALL_MM, join_style="mitre")


def build_scene(
    data: CommuneData, settings: Settings, terrain: Terrain | None = None,
    layers: Layers2D | None = None,
) -> Scene:
    """Construit les pièces des fichiers A (cadre), B (carte) et C (rose).

    `layers` : couches 2D déjà calculées pour ces réglages (sinon calculées ici)."""
    ms, fs, rs = settings.map, settings.frame, settings.rose
    lh = ms.layer_height_mm
    T = ms.ground_thickness_mm
    if layers is None:
        layers = build_layers_2d(data, settings)
    warnings = list(layers.warnings)
    ftype = {f.code: f.type for f in settings.filaments}
    ground_fil = ms.ground_filament

    placement: RosePlacement | None = None
    footprint = ground_footprint(layers, settings)
    if rs.enabled:
        placement = place_rose(layers, settings, settings.commune_name or data.name)
        warnings.extend(placement.warnings)
        if rose_clears_map(footprint, placement):
            layers = apply_rose_zone(layers, placement.box)
        footprint, w = rose_footprint(footprint, placement)
        warnings.extend(w)
    rose_box = placement.box if placement and placement.target == "frame" else None

    if terrain is not None and ms.relief and not terrain.is_flat:
        scale, center = map_frame(data.boundary, ms.max_size_mm)
        terr = terrain
        terr.ground_thickness_mm = T
        terr.vertical_exaggeration = ms.vertical_exaggeration
        terr.bind(scale, center).fit(footprint)
    else:
        if ms.relief and terrain is None:
            warnings.append("Relief demandé mais aucune altitude fournie : sol plat")
        terr = Terrain.flat(T)
    bld = _Builder(terr, footprint)

    # ------------------------------------------------------------ B : carte
    pockets: list[Manifold] = []
    pieces: dict[str, list[Manifold]] = {}  # filament -> pièces (ordre d'apparition)
    lset: dict[str, LayerSetting] = {ls.id: ls for ls in settings.layers}

    def depth_for(ls: LayerSetting | None, fil: str) -> float:
        d = ls.depth_mm if ls else 0.6
        if ftype.get(fil) == "PETG" and ftype.get(ground_fil, "PLA") == "PLA":
            d = max(d, PETG_MIN_DEPTH_MM)
        d = max(lh, round_to_layer(d, lh))
        return min(d, max(lh, T - lh))

    for lid, feats in layers.layers.items():
        if not feats:
            continue
        ls = lset.get(lid)
        if lid == HIGHLIGHT_LAYER:
            fil = settings.highlight.filament
            ls_depth = lset.get(BUILDING_LAYER)
            mode = "raised"
        else:
            if ls is None:
                continue
            fil = ls.filament
            ls_depth = ls
            mode = "raised" if lid == BUILDING_LAYER else ls.mode
        d = depth_for(ls_depth, fil)
        same = fil == ground_fil
        if mode == "raised":
            by_h: dict[float, list[Feature]] = {}
            for f in feats:
                if "height_mm" in f.props:
                    h = float(f.props["height_mm"])
                else:
                    h = round_to_layer(ls.height_mm if ls else 0.4, lh)
                by_h.setdefault(h, []).append(f)
            region = unary_union([f.geom for f in feats])
            if not same:
                pockets.append(bld.band(region.buffer(-OVERLAP_MM, quad_segs=ARC_SEGMENTS), -d, OPEN))
            for h, fl in by_h.items():
                g = unary_union([f.geom for f in fl])
                lo = -OVERLAP_MM if same else -d - OVERLAP_MM
                pieces.setdefault(fil, []).append(bld.band(g, lo, h))
            continue
        region = unary_union([f.geom for f in feats])
        if mode == "flush":
            if same:
                continue
            pockets.append(bld.band(region.buffer(-OVERLAP_MM, quad_segs=ARC_SEGMENTS), -d, OPEN))
            pieces.setdefault(fil, []).append(bld.band(region, -d - OVERLAP_MM, 0.0))
        else:  # recessed
            fill = 0.0 if same else max(2 * lh, 0.4)
            fill = min(fill, max(0.0, T - lh - d))
            pockets.append(bld.band(region.buffer(-OVERLAP_MM, quad_segs=ARC_SEGMENTS), -(d + fill), OPEN))
            if fill > 0:
                pieces.setdefault(fil, []).append(
                    bld.band(region, -(d + fill) - OVERLAP_MM, -d)
                )

    # rose dans le sol de la carte
    recess = max(lh, round_to_layer(rs.recess_mm, lh))
    if placement and placement.target == "map":
        recess = min(recess, max(lh, T - lh))
        pockets.append(bld.band(placement.pocket, -recess, OPEN))

    ground = bld.solid(footprint, 0.0)
    ground = _subtract(ground, pockets)
    parts: list[PartMesh] = []
    same_pieces = pieces.pop(ground_fil, [])
    sol = _union([ground, *same_pieces])
    p = _to_part("B", "carte/sol", ground_fil, sol)
    if p:
        parts.append(p)
    for fil, items in pieces.items():
        p = _to_part("B", f"carte/{fil}", fil, _union(items))
        if p:
            parts.append(p)

    # ------------------------------------------------------------ A : cadre
    if fs.enabled:
        base = fs.base_thickness_mm
        wall_top = terr.max_height_mm + fs.border_height_mm
        logement = footprint.buffer(fs.clearance_mm, quad_segs=ARC_SEGMENTS)
        outer = frame_outline(footprint, settings, rose_box)
        zone = outer.difference(frame_inner(footprint, settings, rose_box))
        plate = outer.difference(logement)
        fond = bld.column(plate, 0.0, base)
        if placement and placement.target == "frame":
            rec = min(recess, max(lh, base - lh))
            fond = fond - bld.column(placement.pocket, base - rec, base + OPEN)
            recess = rec
        zc = max(T, base + lh)
        bordure = _union([
            bld.column(zone.difference(logement), base - OVERLAP_MM, zc),
            bld.column(zone, zc, max(wall_top, zc + lh)),
        ])
        for name, m in (("cadre/fond", fond), ("cadre/bordure", bordure)):
            p = _to_part("A", name, fs.filament, m)
            if p:
                parts.append(p)

    # ------------------------------------------------------------- C : rose
    if placement:
        thick = recess if placement.target == "frame" else min(recess, max(lh, T - lh))
        shapes = placement.shapes
        for name, g in (("rose/etoile", shapes.star), ("rose/cardinaux", shapes.cardinals),
                        ("rose/texte", shapes.text)):
            if g.is_empty:
                continue
            p = _to_part("C", name, rs.filament, bld.column(g, 0.0, thick))
            if p:
                parts.append(p)

    _shift_z(parts)
    return Scene(parts=parts, warnings=warnings,
                 rose_target=placement.target if placement else None)
