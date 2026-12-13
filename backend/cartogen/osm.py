"""Chargement OSM d'une commune via Overpass, avec cache disque JSON par code INSEE."""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np
from shapely.geometry import Polygon

from .errors import DataError
from .layers_osm import assemble_rings, classify
from .projection import to_lonlat
from .types import CommuneData

OVERPASS_URLS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
ESSAIS_PAR_MIROIR = 2
HEADERS = {"User-Agent": "Cartogen/0.1 (outil open source de cartes 3D)"}
TIMEOUT = httpx.Timeout(240.0, connect=10.0)
CACHE_VERSION = 1

# Signature d'un « poster » HTTP : (url, requête) -> JSON décodé. Injectable pour les tests.
Poster = Callable[[str, str], dict]


def cache_dir() -> Path:
    """Dossier de cache (variable CARTOGEN_CACHE_DIR, défaut ./cache)."""
    return Path(os.environ.get("CARTOGEN_CACHE_DIR", "cache"))


def cache_path(insee: str) -> Path:
    return cache_dir() / "osm" / f"{insee}.json"


def query_boundary(insee: str) -> str:
    return (
        "[out:json][timeout:60];\n"
        f'rel["boundary"="administrative"]["admin_level"="8"]["ref:INSEE"="{insee}"];\n'
        "out geom;"
    )


def query_data(insee: str) -> str:
    a = "(area.a)"
    return f"""[out:json][timeout:240];
rel["boundary"="administrative"]["admin_level"="8"]["ref:INSEE"="{insee}"];
map_to_area -> .a;
(
  nwr{a}["building"];
  way{a}["highway"];
  way{a}["railway"];
  nwr{a}["natural"~"^(water|wood|grassland|scrub|heath)$"];
  nwr{a}["waterway"~"^(river|stream|canal|riverbank)$"];
  nwr{a}["landuse"];
  nwr{a}["leisure"~"^(park|garden|pitch|sports_centre|stadium|golf_course)$"];
  nwr{a}["amenity"~"^(parking|grave_yard)$"];
  nwr{a}["place"~"^(square|suburb|neighbourhood|quarter)$"];
  rel{a}["boundary"="administrative"]["admin_level"~"^(9|10)$"];
);
out geom;"""


def _http_post(url: str, query: str) -> dict:
    with httpx.Client(timeout=TIMEOUT, headers=HEADERS) as c:
        r = c.post(url, data={"data": query})
        r.raise_for_status()
        return r.json()


def fetch_overpass(
    query: str, post: Poster | None = None, urls: list[str] | None = None
) -> dict:
    """Interroge les miroirs Overpass dans l'ordre ; repli sur le suivant en cas d'échec."""
    post = post or _http_post
    erreurs: list[str] = []
    for url in urls or OVERPASS_URLS:
        for _ in range(ESSAIS_PAR_MIROIR):
            try:
                data = post(url, query)
                if isinstance(data, dict) and "elements" in data:
                    return data
                erreurs.append(f"{url} : réponse inattendue")
            except (httpx.HTTPError, ValueError) as e:
                erreurs.append(f"{url} : {type(e).__name__}")
    raise DataError("Overpass indisponible (" + " ; ".join(erreurs) + ").")


def parse_boundary(boundary_json: dict) -> tuple[Polygon, str]:
    """Frontière exacte : ways « outer » assemblés, plus grand polygone, en L93."""
    rels = [e for e in boundary_json.get("elements", []) if e.get("type") == "relation"]
    if not rels:
        raise DataError("Frontière de la commune introuvable dans OpenStreetMap.")
    rel = rels[0]
    polys = assemble_rings(rel.get("members", []), "outer")
    if not polys:
        raise DataError("Frontière de la commune non reconstituable (contour non fermé).")
    return max(polys, key=lambda p: p.area), (rel.get("tags") or {}).get("name", "")


def parse_overpass(boundary_json: dict, data_json: dict, insee: str = "") -> CommuneData:
    """Pure : réponses Overpass (`out geom`) -> CommuneData en L93."""
    boundary, name = parse_boundary(boundary_json)
    rel_tags = next(
        (e.get("tags", {}) for e in boundary_json["elements"] if e.get("type") == "relation"), {}
    )
    insee = insee or rel_tags.get("ref:INSEE", "")
    features = classify(data_json.get("elements", []))
    c = boundary.centroid
    lon, lat = to_lonlat(np.array([[c.x, c.y]]))[0]
    return CommuneData(
        insee=insee,
        name=name,
        boundary=boundary,
        features=features,
        center_lonlat=(float(lon), float(lat)),
    )


def load_commune(
    insee: str, force: bool = False, post: Poster | None = None, urls: list[str] | None = None
) -> CommuneData:
    """Charge une commune (cache disque sauf `force`)."""
    if not (insee.isalnum() and 4 <= len(insee) <= 5):
        raise DataError(f"Code INSEE invalide : {insee!r}.")
    path = cache_path(insee)
    if not force and path.exists():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if cached.get("version") == CACHE_VERSION:
                data = parse_overpass(cached["boundary"], cached["data"], insee)
                data.from_cache = True
                return data
        except (ValueError, KeyError, DataError):
            pass  # cache corrompu : on retélécharge
    boundary_json = fetch_overpass(query_boundary(insee), post, urls)
    data_json = fetch_overpass(query_data(insee), post, urls)
    data = parse_overpass(boundary_json, data_json, insee)  # valide avant d'écrire
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"version": CACHE_VERSION, "boundary": boundary_json, "data": data_json}),
        encoding="utf-8",
    )
    tmp.replace(path)
    return data


