"""Catalogue des couches et classement des éléments OSM (sortie `out geom` d'Overpass)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from shapely import make_valid
from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge, polygonize, unary_union

from .projection import to_l93
from .schemas import LayerGroup, LayerMode
from .types import Feature

HAUTEUR_DEFAUT_M = 9.0
HAUTEUR_ETAGE_M = 3.0


@dataclass(frozen=True)
class LayerDef:
    id: str
    label: str
    group: LayerGroup
    color: str
    mode: LayerMode
    priority: int
    width_mm: float | None = None  # mm imprimés ; lignes seulement
    is_line: bool = False


def _l(id, label, group, color, mode, prio, width=None, line=False) -> LayerDef:
    return LayerDef(id, label, group, color, mode, prio, width, line)


LAYER_CATALOG: dict[str, LayerDef] = {
    d.id: d
    for d in [
        _l("neighbourhoods", "Quartiers", "boundaries", "#E3D9C6", "flush", 0),
        _l("veg_grass", "Pelouses et prairies", "vegetation", "#B7D8A0", "flush", 10),
        _l("veg_forest", "Forêts et bois", "vegetation", "#5E9A5A", "flush", 11),
        _l("veg_orchard", "Vergers et vignes", "vegetation", "#A5C27A", "flush", 12),
        _l("veg_allotments", "Jardins ouvriers", "vegetation", "#C3D69B", "flush", 13),
        _l("veg_parks", "Parcs et jardins", "vegetation", "#8CC17E", "flush", 14),
        _l("veg_sports", "Terrains de sport", "vegetation", "#9CCB93", "flush", 15),
        _l("veg_cemetery", "Cimetières", "vegetation", "#A9BFA0", "flush", 16),
        _l("water_area", "Plans d'eau et rivières", "water", "#7FB2E5", "flush", 20),
        _l("water_line", "Cours d'eau (lignes)", "water", "#7FB2E5", "flush", 22, 0.8, True),
        _l("parking", "Parkings", "parking", "#D9D9D9", "flush", 25),
        _l("plaza", "Places et zones piétonnes", "plazas", "#EFE6D2", "flush", 28),
        _l("roads_path", "Chemins et pistes cyclables", "roads", "#C9B79C", "flush", 29, 0.4, True),
        _l("roads_service", "Voies de service", "roads", "#FFFFFF", "flush", 30, 0.4, True),
        _l("roads_pedestrian", "Rues piétonnes", "roads", "#F2E8D5", "flush", 31, 0.5, True),
        _l("roads_residential", "Rues résidentielles", "roads", "#FFFFFF", "flush", 32, 0.6, True),
        _l("roads_tertiary", "Routes tertiaires", "roads", "#FFF2B3", "flush", 34, 0.8, True),
        _l("roads_secondary", "Routes secondaires", "roads", "#F9D77E", "flush", 36, 1.0, True),
        _l("roads_primary", "Routes primaires", "roads", "#F4B860", "flush", 38, 1.2, True),
        _l("roads_trunk", "Voies rapides", "roads", "#EE9B4D", "flush", 40, 1.4, True),
        _l("roads_motorway", "Autoroutes", "roads", "#E06C4C", "flush", 42, 1.6, True),
        _l("railway", "Voies ferrées", "rail", "#6B6B6B", "flush", 45, 0.6, True),
        _l("buildings", "Bâtiments", "buildings", "#C8B5A2", "raised", 60),
    ]
}

# --------------------------------------------------------------------------- règles

_ROUTES = {
    "motorway": "roads_motorway", "motorway_link": "roads_motorway",
    "trunk": "roads_trunk", "trunk_link": "roads_trunk",
    "primary": "roads_primary", "primary_link": "roads_primary",
    "secondary": "roads_secondary", "secondary_link": "roads_secondary",
    "tertiary": "roads_tertiary", "tertiary_link": "roads_tertiary",
    "residential": "roads_residential", "unclassified": "roads_residential",
    "living_street": "roads_residential",
    "service": "roads_service",
    "pedestrian": "roads_pedestrian",
    "footway": "roads_path", "path": "roads_path", "cycleway": "roads_path",
    "track": "roads_path", "bridleway": "roads_path", "steps": "roads_path",
}
_RAILS = {"rail", "light_rail", "tram", "narrow_gauge", "funicular", "monorail"}
_WATER_LINES = {"river", "stream", "canal"}
_VEG = {
    ("leisure", "park"): "veg_parks", ("leisure", "garden"): "veg_parks",
    ("landuse", "forest"): "veg_forest", ("natural", "wood"): "veg_forest",
    ("landuse", "grass"): "veg_grass", ("landuse", "meadow"): "veg_grass",
    ("landuse", "village_green"): "veg_grass", ("landuse", "recreation_ground"): "veg_grass",
    ("natural", "grassland"): "veg_grass", ("natural", "scrub"): "veg_grass",
    ("natural", "heath"): "veg_grass",
    ("leisure", "pitch"): "veg_sports", ("leisure", "sports_centre"): "veg_sports",
    ("leisure", "stadium"): "veg_sports", ("leisure", "golf_course"): "veg_sports",
    ("landuse", "cemetery"): "veg_cemetery", ("amenity", "grave_yard"): "veg_cemetery",
    ("landuse", "allotments"): "veg_allotments",
    ("landuse", "orchard"): "veg_orchard", ("landuse", "vineyard"): "veg_orchard",
}
_QUARTIERS = {"suburb", "neighbourhood", "quarter"}


# ----------------------------------------------------------------------- utilitaires

_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def _num(v) -> float | None:
    """Premier nombre d'une valeur OSM (« 12 m », « 9,5 », « 3;4 »)."""
    if v is None:
        return None
    m = _NUM.search(str(v))
    return float(m.group().replace(",", ".")) if m else None


def building_height(tags: dict) -> float:
    """Hauteur en mètres : height, building:height, building:levels*3+1, sinon 9 m."""
    for k in ("height", "building:height"):
        h = _num(tags.get(k))
        if h is not None and h > 0:
            return h
    n = _num(tags.get("building:levels"))
    if n is not None and n > 0:
        return n * HAUTEUR_ETAGE_M + 1.0
    return HAUTEUR_DEFAUT_M


def is_underground(tags: dict) -> bool:
    """Tunnel, souterrain ou layer < 0 (viaducs/ponts non concernés)."""
    t = tags.get("tunnel")
    if t and t != "no":
        return True
    if tags.get("location") == "underground":
        return True
    layers = [float(x) for x in _NUM.findall(str(tags.get("layer", "")).replace(",", "."))]
    return bool(layers) and min(layers) < 0


def _coords(geometry: list[dict]) -> np.ndarray:
    return np.array([[p["lon"], p["lat"]] for p in geometry], dtype=float)


def _fix(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    if not geom.is_valid:
        geom = make_valid(geom)
    polys = [g for g in getattr(geom, "geoms", [geom]) if isinstance(g, Polygon)]
    return [p for p in polys if not p.is_empty and p.area > 0]


def way_polygon_l93(geometry: list[dict]) -> list[Polygon]:
    if len(geometry) < 4:
        return []
    c = to_l93(_coords(geometry))
    if not np.allclose(c[0], c[-1]):
        return []
    return _fix(Polygon(c))


def assemble_rings(members: list[dict], role: str) -> list[Polygon]:
    """Assemble les ways d'un rôle (linemerge + polygonize) -> polygones L93."""
    lines = [
        LineString(to_l93(_coords(m["geometry"])))
        for m in members
        if m.get("type", "way") == "way" and m.get("role") == role and len(m.get("geometry", [])) >= 2
    ]
    if not lines:
        return []
    union = unary_union(lines)
    merged = linemerge(union) if union.geom_type == "MultiLineString" else union
    return list(polygonize(merged))


def relation_polygons(el: dict) -> list[Polygon]:
    """Multipolygone : extérieurs assemblés moins intérieurs."""
    members = el.get("members", [])
    outers = assemble_rings(members, "outer")
    inners = assemble_rings(members, "inner")
    out: list[Polygon] = []
    for o in outers:
        holes = [i for i in inners if o.contains(i.representative_point())]
        geom = o.difference(unary_union(holes)) if holes else o
        out.extend(_fix(geom))
    return out


def element_polygons(el: dict) -> list[Polygon]:
    if el["type"] == "way":
        return way_polygon_l93(el.get("geometry", []))
    if el["type"] == "relation":
        return relation_polygons(el)
    return []


def element_line(el: dict) -> LineString | None:
    g = el.get("geometry") if el["type"] == "way" else None
    if not g or len(g) < 2:
        return None
    ls = LineString(to_l93(_coords(g)))
    return ls if ls.length > 0 else None


# --------------------------------------------------------------------------- classement


def _polygon_layer(tags: dict) -> str | None:
    """Couche surfacique d'un élément, ou None."""
    b = tags.get("building")
    if b and b != "no":
        return "buildings"
    if tags.get("natural") == "water" or tags.get("waterway") == "riverbank" \
            or tags.get("landuse") == "reservoir":
        return "water_area"
    if tags.get("amenity") == "parking":
        return "parking"
    if tags.get("place") == "square" or (
        tags.get("highway") == "pedestrian" and tags.get("area") == "yes"
    ):
        return "plaza"
    for k in ("leisure", "landuse", "natural", "amenity"):
        lid = _VEG.get((k, tags.get(k)))
        if lid:
            return lid
    if tags.get("place") in _QUARTIERS or (
        tags.get("boundary") == "administrative" and tags.get("admin_level") in ("9", "10")
    ):
        return "neighbourhoods"
    return None


def _line_layer(tags: dict) -> str | None:
    if tags.get("area") == "yes":
        return None
    hw = tags.get("highway")
    if hw in _ROUTES:
        return _ROUTES[hw]
    if tags.get("railway") in _RAILS:
        return "railway"
    if tags.get("waterway") in _WATER_LINES:
        return "water_line"
    return None


def classify(raw: list[dict]) -> dict[str, list[Feature]]:
    """Range les éléments Overpass (`out geom`) dans les couches du catalogue.

    Sortie : id de couche -> Features en Lambert 93 (m). Lignes = LineString,
    surfaces = Polygon. Seules les couches non vides sont présentes.
    """
    out: dict[str, list[Feature]] = {}

    def add(lid: str, geom: BaseGeometry, props: dict) -> None:
        out.setdefault(lid, []).append(Feature(geom=geom, props=props))

    for el in raw:
        tags = el.get("tags") or {}
        if el.get("type") not in ("way", "relation") or not tags:
            continue
        if el["type"] == "relation" and tags.get("type") not in ("multipolygon", "boundary"):
            continue
        osm_id = f"{el['type']}/{el['id']}"
        name = tags.get("name")

        lid = _polygon_layer(tags) if (el["type"] == "relation" or _is_closed(el)) else None
        if lid is not None:
            for poly in element_polygons(el):
                props: dict = {"osm_id": osm_id}
                if name:
                    props["name"] = name
                if lid == "buildings":
                    props["height_m"] = building_height(tags)
                add(lid, poly, props)
            continue

        if el["type"] != "way":
            continue
        lid = _line_layer(tags)
        if lid is None or is_underground(tags):
            continue
        line = element_line(el)
        if line is not None:
            props = {"osm_id": osm_id}
            if name:
                props["name"] = name
            add(lid, line, props)
    return out


def _is_closed(el: dict) -> bool:
    g = el.get("geometry") or []
    return len(g) >= 4 and g[0] == g[-1]


__all__ = [
    "LAYER_CATALOG",
    "LayerDef",
    "assemble_rings",
    "building_height",
    "classify",
    "is_underground",
    "relation_polygons",
]
