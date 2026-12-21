"""Géométrie 2D : mise à l'échelle, nettoyage, priorités, bâtiments.

Entrée : `CommuneData` (Lambert 93, mètres). Sortie : `Layers2D` en millimètres,
centré en (0, 0), Y vers le nord (pas de miroir).
"""
from __future__ import annotations

import math
from collections.abc import Iterable

import shapely
from shapely import make_valid
from shapely.affinity import affine_transform
from shapely.affinity import scale as affine_scale
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .schemas import Settings
from .types import CommuneData, Feature, Layers2D

BUILDING_LAYER = "buildings"
HIGHLIGHT_LAYER = "highlight"
# Plus petite largeur du bâtiment mis en avant (mm imprimés) : sur une grande commune, une
# maison ne fait qu'une fraction de mm et serait introuvable sur la carte.
HIGHLIGHT_MIN_MM = 2.0
HIGHLIGHT_NEIGHBOUR_MM = 10.0  # rayon (mm imprimés) des voisins servant de référence de hauteur
_LINE_TYPES = {"LineString", "MultiLineString", "LinearRing"}
# Segments par quart de cercle des buffers des lignes (shapely : 16 par défaut). Avec 4, le
# polygone s'écarte de l'arc de moins de 2 % du rayon (< 0,01 mm) : invisible à l'impression,
# mais 2 à 3 fois moins de sommets.
ARC_SEGMENTS = 4
# Rayon majoré pour que le polygone soit circonscrit à l'arc : une ligne de la largeur de la
# buse garde partout au moins cette largeur et survit à l'ouverture de `clean_polygons`.
_ARC_COMP = 1 / math.cos(math.pi / (4 * ARC_SEGMENTS))
# Segments par quart de cercle du nettoyage morphologique (rayon buse/2) : 8 donne les mêmes
# surfaces à 0,3 % près que 16, pour ~20 % de temps en moins sur une grande commune.
CLEAN_ARC_SEGMENTS = 8
# Tolérance de simplification des couches 2D (mm imprimés), bien sous la résolution de la buse.
SIMPLIFY_2D_MM = 0.02


def map_frame(boundary: BaseGeometry, max_size_mm: float) -> tuple[float, tuple[float, float]]:
    """(échelle mm/m, centre L93) pour que le plus grand côté mesure `max_size_mm`."""
    minx, miny, maxx, maxy = boundary.bounds
    side = max(maxx - minx, maxy - miny)
    if side <= 0:
        raise ValueError("Frontière communale dégénérée")
    return max_size_mm / side, ((minx + maxx) / 2, (miny + maxy) / 2)


def to_mm(geom: BaseGeometry, scale: float, center: tuple[float, float]) -> BaseGeometry:
    cx, cy = center
    return affine_transform(geom, [scale, 0, 0, scale, -cx * scale, -cy * scale])


def round_to_layer(value: float, step: float = 0.2) -> float:
    """Arrondi au multiple de la hauteur de couche le plus proche."""
    return round(round(value / step) * step, 6)


def polygons_of(geom: BaseGeometry | None) -> list[Polygon]:
    """Liste des polygones non vides d'une géométrie quelconque."""
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(polygons_of(g))
        return out
    return []


def clean_polygons(geom: BaseGeometry, nozzle: float, *, close: bool = True) -> BaseGeometry:
    """Fermeture puis ouverture morphologique de rayon buse/2, puis fragments < buse retirés."""
    if geom.is_empty:
        return geom
    r = nozzle / 2
    g = make_valid(geom)
    q = CLEAN_ARC_SEGMENTS
    if close:
        g = g.buffer(r, quad_segs=q).buffer(-r, quad_segs=q)
    g = g.buffer(-r, quad_segs=q).buffer(r, quad_segs=q)
    return _drop_small(g, nozzle)


def _drop_small(geom: BaseGeometry, nozzle: float) -> BaseGeometry:
    polys = polygons_of(geom)
    keep = [p for p in polys if p.area >= nozzle * nozzle]
    if not keep:
        return Polygon()
    if len(keep) == 1:
        return keep[0]
    return unary_union(keep)


def _line_to_area(geom: BaseGeometry, width_mm: float) -> BaseGeometry:
    return geom.buffer(width_mm / 2 * _ARC_COMP, quad_segs=ARC_SEGMENTS)


def _layer_geometry(
    feats: Iterable[Feature], scale: float, center: tuple[float, float], width_mm: float
) -> BaseGeometry:
    parts: list[BaseGeometry] = []
    for f in feats:
        g = to_mm(f.geom, scale, center)
        if g.is_empty:
            continue
        if g.geom_type in _LINE_TYPES:
            parts.append(_line_to_area(g, width_mm))
        elif hasattr(g, "geoms"):
            for sub in g.geoms:
                if sub.geom_type in _LINE_TYPES:
                    parts.append(_line_to_area(sub, width_mm))
                elif sub.geom_type in ("Polygon", "MultiPolygon"):
                    parts.append(sub)
        elif g.geom_type == "Polygon":
            parts.append(g)
    return unary_union(parts) if parts else Polygon()


def _at_least(geom: BaseGeometry, min_mm: float, boundary: BaseGeometry) -> BaseGeometry:
    """Agrandit `geom` autour de son centre pour que sa plus petite largeur atteigne `min_mm`."""
    if geom.is_empty:
        return geom
    rect = geom.minimum_rotated_rectangle
    xs, ys = rect.exterior.coords.xy if rect.geom_type == "Polygon" else ([0], [0])
    sides = [math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(len(xs) - 1)]
    short = min(sides) if sides else 0.0
    if short >= min_mm:
        return geom
    if short < 1e-6:  # dégénéré : simple carré centré
        c = geom.centroid
        return box(c.x - min_mm / 2, c.y - min_mm / 2, c.x + min_mm / 2, c.y + min_mm / 2)
    k = min_mm / short
    return affine_scale(geom, k, k, origin=geom.centroid).intersection(boundary)


def _building_height_mm(props: dict, settings: Settings) -> float:
    m = settings.map
    h_m = props.get("height_m")
    if not h_m or h_m <= 0:
        h_m = m.building_default_height_m
    h = min(h_m * m.building_scale_mm_per_m, m.building_cap_mm)
    return max(m.layer_height_mm, round_to_layer(h, m.layer_height_mm))


def _buildings(
    data: CommuneData, settings: Settings, scale: float, center: tuple[float, float],
    boundary_mm: Polygon, keep_id: str | None = None,
) -> list[Feature]:
    """Bâtiments dilatés, hauteurs plafonnées et arrondies (avant priorités).

    `keep_id` : bâtiment conservé même s'il est trop petit pour la buse (mis en avant)."""
    m = settings.map
    out: list[Feature] = []
    shapely.prepare(boundary_mm)
    for f in data.features.get(BUILDING_LAYER, []):
        g = to_mm(f.geom, scale, center)
        if g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        g = make_valid(g).buffer(m.building_dilation_mm, join_style="mitre", mitre_limit=2.0)
        if not boundary_mm.contains(g):  # la plupart des bâtiments sont loin de la frontière
            g = g.intersection(boundary_mm)
        if keep_id is None or str(f.props.get("osm_id")) != keep_id:
            g = _drop_small(g, m.nozzle_mm)
        if g.is_empty:
            continue
        props = dict(f.props)
        props["height_mm"] = _building_height_mm(f.props, settings)
        out.append(Feature(g, props))
    return out


class _Occupied:
    """Zones déjà prises par les couches de priorité supérieure.

    Plutôt que d'unir au fur et à mesure une géométrie de plus en plus grosse (coûteux sur
    une grande commune), garde la liste des polygones et un index spatial : chaque polygone
    n'est découpé que par les zones occupées qu'il touche."""

    def __init__(self) -> None:
        self._polys: list[BaseGeometry] = []
        self._tree: STRtree | None = None

    def __bool__(self) -> bool:
        return bool(self._polys)

    def add(self, geoms: Iterable[BaseGeometry]) -> None:
        new = [p for g in geoms for p in polygons_of(g)]
        if new:
            self._polys.extend(new)
            self._tree = None

    def cut(self, geom: BaseGeometry) -> BaseGeometry:
        """`geom` privé des zones occupées."""
        if not self._polys or geom.is_empty:
            return geom
        if self._tree is None:
            self._tree = STRtree(self._polys)
        out: list[BaseGeometry] = []
        for p in polygons_of(geom):
            idx = self._tree.query(p, predicate="intersects")
            if len(idx) == 0:
                out.append(p)
                continue
            d = p.difference(unary_union([self._polys[i] for i in idx]))
            if not d.is_empty:
                out.append(d)
        if not out:
            return Polygon()
        return out[0] if len(out) == 1 else unary_union(out)


def build_layers_2d(data: CommuneData, settings: Settings) -> Layers2D:
    """Couches 2D nettoyées, priorisées, en mm centrées (voir module)."""
    m = settings.map
    nozzle = m.nozzle_mm
    scale, center = map_frame(data.boundary, m.max_size_mm)
    boundary = to_mm(data.boundary, scale, center)
    if not isinstance(boundary, Polygon):
        boundary = max(polygons_of(boundary), key=lambda p: p.area)
    warnings: list[str] = []

    # --- bâtiment mis en avant
    hid = settings.highlight.osm_id
    all_buildings = _buildings(data, settings, scale, center, boundary,
                               str(hid) if hid else None)
    highlight_feats: list[Feature] = []
    if hid:
        match = [b for b in all_buildings if str(b.props.get("osm_id")) == str(hid)]
        if not match:
            warnings.append(f"Bâtiment mis en avant introuvable : {hid}")
        else:
            geom = _at_least(unary_union([b.geom for b in match]), HIGHLIGHT_MIN_MM, boundary)
            # Référence = le plus haut des bâtiments voisins (et du bâtiment lui-même), pas de
            # toute la commune : sinon une tour lointaine en fait une tour à son tour.
            near = geom.buffer(HIGHLIGHT_NEIGHBOUR_MM)
            h_max = max(b.props["height_mm"] for b in all_buildings
                        if str(b.props.get("osm_id")) == str(hid) or b.geom.intersects(near))
            height = round_to_layer(h_max + settings.highlight.extra_height_mm, m.layer_height_mm)
            props = dict(match[0].props)
            props.update(height_mm=height, highlight=True)
            for p in polygons_of(geom):
                highlight_feats.append(Feature(p, dict(props)))
            all_buildings = [b for b in all_buildings if str(b.props.get("osm_id")) != str(hid)]

    # --- ordre de priorité (croissante), stable
    active = [
        (ls.priority, i, ls) for i, ls in enumerate(settings.layers) if ls.enabled
    ]
    active.sort(key=lambda t: (t[0], t[1]))

    occupied = _Occupied()
    results: dict[str, list[Feature]] = {}

    if highlight_feats:
        occupied.add(f.geom for f in highlight_feats)
        results[HIGHLIGHT_LAYER] = highlight_feats

    for _, _, ls in reversed(active):
        if ls.id == BUILDING_LAYER:
            feats: list[Feature] = []
            for b in all_buildings:
                g = _drop_small(occupied.cut(b.geom), nozzle)
                for p in polygons_of(g):
                    feats.append(Feature(p, dict(b.props)))
            occupied.add(f.geom for f in feats)
            results[ls.id] = feats
            continue
        width = max(nozzle, ls.width_mm or nozzle)
        raw = _layer_geometry(data.features.get(ls.id, []), scale, center, width)
        if raw.is_empty:
            results[ls.id] = []
            continue
        g = clean_polygons(raw, nozzle).intersection(boundary)
        g = _drop_small(g, nozzle)
        if occupied and not g.is_empty:
            g = occupied.cut(g)
            g = clean_polygons(g, nozzle, close=False)
        polys = polygons_of(g)
        occupied.add(polys)
        results[ls.id] = [Feature(p, {}) for p in polys]

    ordered: dict[str, list[Feature]] = {}
    for _, _, ls in active:
        ordered[ls.id] = _simplified(results.get(ls.id, []))
    if HIGHLIGHT_LAYER in results:
        ordered[HIGHLIGHT_LAYER] = _simplified(results[HIGHLIGHT_LAYER])
    return Layers2D(boundary=boundary, scale=scale, layers=ordered, warnings=warnings)


def _simplified(feats: list[Feature]) -> list[Feature]:
    """Simplifie chaque polygone à SIMPLIFY_2D_MM : moins de sommets, donc des solides 3D
    bien plus légers (booléens manifold3d et 3MF) pour un rendu imprimé identique."""
    out = []
    for f in feats:
        g = f.geom.simplify(SIMPLIFY_2D_MM, preserve_topology=True)
        if not g.is_empty:
            out.append(Feature(g, f.props))
    return out


def union_of(features: Iterable[Feature]) -> BaseGeometry:
    geoms = [f.geom for f in features]
    return unary_union(geoms) if geoms else MultiPolygon()


def ground_footprint(layers: Layers2D, settings: Settings) -> Polygon:
    """Emprise du sol de la carte (pièce B) : frontière + marge du cadre (0 si pas de cadre)."""
    margin = settings.frame.margin_mm if settings.frame.enabled else 0.0
    g = layers.boundary.buffer(margin, join_style="round") if margin > 0 else layers.boundary
    return max(polygons_of(g), key=lambda p: p.area)
