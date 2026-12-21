"""Chargement OSM d'une commune via Overpass, avec cache disque JSON par code INSEE.

Robustesse : plusieurs miroirs, réessais avec attente croissante, durée totale plafonnée,
rejet des réponses tronquées (`remark` d'Overpass), repli sur l'ancien cache, et import
d'un fichier JSON Overpass quand aucun serveur ne répond.
"""
from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, urlsplit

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
OVERPASS_TURBO = "https://overpass-turbo.eu/"
ESSAIS_PAR_MIROIR = 2
ATTENTE_BASE_S = 3.0  # attente avant le 2e essai sur un miroir (doublée ensuite)
ATTENTE_MAX_S = 30.0  # plafond d'un `Retry-After`
DUREE_MAX_S = 480.0  # budget total d'un chargement (frontière + données), tous miroirs confondus
HEADERS = {"User-Agent": "Cartogen/0.1 (outil open source de cartes 3D)"}
TIMEOUT_LECTURE_S = 240.0
TIMEOUT_CONNEXION_S = 10.0
CACHE_VERSION = 1

# Signature d'un « poster » HTTP : (url, requête) -> JSON décodé. Injectable pour les tests.
Poster = Callable[[str, str], dict]

# Horloge et attente, remplaçables dans les tests.
_now = time.monotonic
_sleep = time.sleep


def overpass_urls() -> list[str]:
    """Miroirs à interroger, dans l'ordre (variable CARTOGEN_OVERPASS_URLS, séparés par des virgules)."""
    env = os.environ.get("CARTOGEN_OVERPASS_URLS", "")
    urls = [u.strip() for u in env.split(",") if u.strip()]
    return urls or list(OVERPASS_URLS)


def cache_dir() -> Path:
    """Dossier de cache (variable CARTOGEN_CACHE_DIR, défaut ./cache)."""
    return Path(os.environ.get("CARTOGEN_CACHE_DIR", "cache"))


def cache_path(insee: str) -> Path:
    return cache_dir() / "osm" / f"{insee}.json"


def _sel_commune(insee: str) -> str:
    return f'rel["boundary"="administrative"]["admin_level"="8"]["ref:INSEE"="{insee}"]'


_FILTRES = """  nwr{a}["building"];
  way{a}["highway"];
  way{a}["railway"];
  nwr{a}["natural"~"^(water|wood|grassland|scrub|heath)$"];
  nwr{a}["waterway"~"^(river|stream|canal|riverbank)$"];
  nwr{a}["landuse"];
  nwr{a}["leisure"~"^(park|garden|pitch|sports_centre|stadium|golf_course)$"];
  nwr{a}["amenity"~"^(parking|grave_yard)$"];
  nwr{a}["place"~"^(square|suburb|neighbourhood|quarter)$"];
  rel{a}["boundary"="administrative"]["admin_level"~"^(9|10)$"];"""


def query_boundary(insee: str) -> str:
    return f"[out:json][timeout:60];\n{_sel_commune(insee)};\nout geom;"


def query_data(insee: str) -> str:
    return f"""[out:json][timeout:240];
{_sel_commune(insee)};
map_to_area -> .a;
(
{_FILTRES.format(a="(area.a)")}
);
out geom;"""


def query_import(insee: str) -> str:
    """Requête unique (frontière + données) à exécuter hors de l'appli puis à importer."""
    return f"""[out:json][timeout:600];
{_sel_commune(insee)} -> .c;
.c out geom;
.c map_to_area -> .a;
(
{_FILTRES.format(a="(area.a)")}
);
out geom;"""


def import_links(insee: str) -> tuple[str, list[str]]:
    """(lien overpass-turbo, liens de téléchargement direct par miroir) pour la requête d'import."""
    q = quote(query_import(insee), safe="")
    return f"{OVERPASS_TURBO}?Q={q}", [f"{u}?data={q}" for u in overpass_urls()]


# ------------------------------------------------------------------ HTTP


def _http_post(url: str, query: str, timeout: float = TIMEOUT_LECTURE_S) -> dict:
    t = httpx.Timeout(max(timeout, 1.0), connect=min(TIMEOUT_CONNEXION_S, max(timeout, 1.0)))
    with httpx.Client(timeout=t, headers=HEADERS) as c:
        r = c.post(url, data={"data": query})
        r.raise_for_status()
        return r.json()


class _Echec(Exception):
    """Échec d'un essai : motif lisible, réessayer ce miroir ou non, attente imposée."""

    def __init__(self, motif: str, reessayer: bool = True, attente: float | None = None):
        super().__init__(motif)
        self.motif = motif
        self.reessayer = reessayer
        self.attente = attente


def _retry_after(r: httpx.Response) -> float | None:
    try:
        return float(r.headers.get("Retry-After", ""))
    except ValueError:
        return None


def _qualifie(e: Exception) -> _Echec:
    """Traduit une exception réseau en motif lisible et décide s'il faut réessayer."""
    if isinstance(e, httpx.TimeoutException):
        return _Echec("délai dépassé")
    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        if code == 429:
            return _Echec("trop de requêtes (429)", attente=_retry_after(e.response))
        if code in (502, 503, 504):
            return _Echec(f"serveur saturé ({code})")
        if code == 403:
            return _Echec("accès refusé (403, adresse IP peut-être bloquée)", reessayer=False)
        if code == 400:
            return _Echec("requête refusée (400)", reessayer=False)
        if code >= 500:
            return _Echec(f"erreur du serveur ({code})")
        return _Echec(f"réponse HTTP {code}", reessayer=False)
    if isinstance(e, httpx.HTTPError):
        return _Echec("serveur injoignable")
    return _Echec("réponse illisible")  # ValueError : JSON invalide (page d'erreur HTML…)


def check_overpass_json(data: object) -> None:
    """Lève `_Echec` si la réponse n'est pas un résultat Overpass complet.

    Overpass répond souvent en HTTP 200 quand une requête dépasse son délai ou sa mémoire :
    `elements` est alors tronqué et un champ `remark` décrit l'erreur.
    """
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list):
        raise _Echec("réponse inattendue")
    remark = str(data.get("remark") or "").lower()
    if remark and any(m in remark for m in ("error", "timed out", "timeout", "memory")):
        raise _Echec("requête interrompue par le serveur (délai ou mémoire), résultat tronqué")


def _hote(url: str) -> str:
    return urlsplit(url).hostname or url


def fetch_overpass(
    query: str,
    post: Poster | None = None,
    urls: list[str] | None = None,
    deadline: float | None = None,
) -> dict:
    """Interroge les miroirs dans l'ordre ; réessaie, puis bascule sur le suivant.

    `deadline` (horloge `_now`) borne la durée totale ; défaut : maintenant + DUREE_MAX_S.
    """
    deadline = deadline if deadline is not None else _now() + DUREE_MAX_S

    def restant() -> float:
        return deadline - _now()

    def defaut(url: str, q: str) -> dict:
        return _http_post(url, q, timeout=min(TIMEOUT_LECTURE_S, restant()))

    post = post or defaut
    erreurs: list[str] = []
    budget_epuise = False
    for url in urls or overpass_urls():
        motifs: list[str] = []
        for essai in range(ESSAIS_PAR_MIROIR):
            if restant() <= 0:
                budget_epuise = True
                break
            try:
                data = post(url, query)
                check_overpass_json(data)
                return data
            except _Echec as e:
                echec = e
            except (httpx.HTTPError, ValueError) as e:
                echec = _qualifie(e)
            motifs.append(echec.motif)
            if not echec.reessayer or essai == ESSAIS_PAR_MIROIR - 1:
                break
            attente = min(echec.attente or ATTENTE_BASE_S * 2**essai, ATTENTE_MAX_S)
            if attente >= restant():
                break
            _sleep(attente)
        if motifs:
            uniques = list(dict.fromkeys(motifs))
            erreurs.append(f"{_hote(url)} : {', '.join(uniques)}")
        if budget_epuise:
            break
    detail = " ; ".join(erreurs) or "aucun serveur interrogé"
    debut = (
        f"Durée maximale de chargement ({DUREE_MAX_S / 60:.0f} min) dépassée"
        if budget_epuise
        else "Aucun serveur Overpass n'a répondu correctement"
    )
    raise DataError(
        f"{debut} ({detail}). Réessayez dans quelques minutes, ou importez un fichier "
        "JSON Overpass (rubrique « Importer un fichier OSM »)."
    )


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


def _valide_insee(insee: str) -> None:
    if not (insee.isalnum() and 4 <= len(insee) <= 5):
        raise DataError(f"Code INSEE invalide : {insee!r}.")


def _lire_cache(insee: str) -> CommuneData | None:
    path = cache_path(insee)
    if not path.exists():
        return None
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if cached.get("version") != CACHE_VERSION:
            return None
        data = parse_overpass(cached["boundary"], cached["data"], insee)
    except (ValueError, KeyError, TypeError, AttributeError, DataError):
        return None  # cache corrompu : on retélécharge
    data.from_cache = True
    return data


def _ecrire_cache(insee: str, boundary_json: dict, data_json: dict, source: str) -> None:
    path = cache_path(insee)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            {"version": CACHE_VERSION, "source": source, "boundary": boundary_json, "data": data_json}
        ),
        encoding="utf-8",
    )
    tmp.replace(path)


def load_commune(
    insee: str, force: bool = False, post: Poster | None = None, urls: list[str] | None = None
) -> CommuneData:
    """Charge une commune (cache disque sauf `force`).

    Si le téléchargement échoue alors qu'un cache valide existe (rechargement forcé),
    on garde ce cache et on le signale dans `warning`.
    """
    _valide_insee(insee)
    if not force:
        cached = _lire_cache(insee)
        if cached is not None:
            return cached
    try:
        deadline = _now() + DUREE_MAX_S
        boundary_json = fetch_overpass(query_boundary(insee), post, urls, deadline)
        data_json = fetch_overpass(query_data(insee), post, urls, deadline)
        data = parse_overpass(boundary_json, data_json, insee)  # valide avant d'écrire
    except DataError as e:
        cached = _lire_cache(insee) if force else None
        if cached is None:
            raise
        cached.warning = f"Données non rafraîchies, ancienne version du cache conservée. {e}"
        return cached
    _ecrire_cache(insee, boundary_json, data_json, "overpass")
    return data


def split_import(insee: str, raw: object) -> tuple[dict, dict]:
    """Sépare un JSON Overpass importé (requête `query_import`) en (frontière, données)."""
    try:
        check_overpass_json(raw)
    except _Echec as e:
        raise DataError(
            f"Fichier OSM non utilisable : {e.motif}. Il faut un export JSON d'Overpass "
            "(« out geom »), obtenu avec la requête proposée par l'appli."
        ) from None
    assert isinstance(raw, dict)
    elements = [e for e in raw["elements"] if isinstance(e, dict)]

    def est_frontiere(e: dict) -> bool:
        t = e.get("tags") or {}
        return (
            e.get("type") == "relation"
            and t.get("boundary") == "administrative"
            and t.get("admin_level") == "8"
            and t.get("ref:INSEE") == insee
        )

    frontieres = [e for e in elements if est_frontiere(e)]
    if not frontieres:
        raise DataError(
            f"Le fichier ne contient pas la frontière de la commune INSEE {insee} "
            "(relation boundary=administrative, admin_level=8, avec sa géométrie). "
            "Vérifiez la commune choisie et utilisez la requête proposée par l'appli."
        )
    autres = [e for e in elements if not est_frontiere(e)]
    return {"elements": frontieres[:1]}, {"elements": autres}


def import_commune(insee: str, raw: object) -> CommuneData:
    """Charge une commune depuis un JSON Overpass fourni par l'utilisateur, et le met en cache."""
    _valide_insee(insee)
    boundary_json, data_json = split_import(insee, raw)
    data = parse_overpass(boundary_json, data_json, insee)
    if not any(data.features.values()):
        raise DataError("Le fichier contient la frontière mais aucune donnée cartographiable.")
    _ecrire_cache(insee, boundary_json, data_json, "import")
    return data
