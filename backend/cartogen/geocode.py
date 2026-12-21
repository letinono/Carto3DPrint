"""Géocodage via l'API Adresse (api-adresse.data.gouv.fr)."""
from __future__ import annotations

import httpx
import numpy as np

from .errors import DataError
from .projection import to_l93
from .schemas import AddressHit, CommuneSuggestion

SEARCH_URL = "https://api-adresse.data.gouv.fr/search/"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)


def _get(params: dict, client: httpx.Client | None = None) -> list[dict]:
    try:
        if client is not None:
            r = client.get(SEARCH_URL, params=params)
        else:
            with httpx.Client(timeout=TIMEOUT) as c:
                r = c.get(SEARCH_URL, params=params)
        r.raise_for_status()
        return r.json().get("features", [])
    except httpx.HTTPError as e:
        raise DataError(f"Service de géocodage indisponible ({type(e).__name__}).") from e
    except ValueError as e:
        raise DataError("Réponse du service de géocodage illisible.") from e


def search_communes(q: str, client: httpx.Client | None = None) -> list[CommuneSuggestion]:
    """Recherche de communes par nom (8 résultats max)."""
    q = q.strip()
    if len(q) < 2:
        return []
    feats = _get({"q": q, "type": "municipality", "limit": 8}, client)
    out: list[CommuneSuggestion] = []
    for f in feats:
        p = f.get("properties", {})
        coords = f.get("geometry", {}).get("coordinates")
        insee = p.get("citycode")
        if not insee or not coords:
            continue
        out.append(
            CommuneSuggestion(
                insee=str(insee),
                name=p.get("name") or p.get("city") or p.get("label", ""),
                postcode=p.get("postcode"),
                context=p.get("context"),
                lon=float(coords[0]),
                lat=float(coords[1]),
            )
        )
    return out


def search_address(
    q: str, insee: str | None = None, client: httpx.Client | None = None
) -> list[AddressHit]:
    """Recherche d'adresse, restreinte à la commune `insee` si fournie."""
    q = q.strip()
    if len(q) < 3:
        return []
    params: dict = {"q": q, "limit": 8}
    if insee:
        params["citycode"] = insee
    out: list[AddressHit] = []
    for f in _get(params, client):
        p = f.get("properties", {})
        coords = f.get("geometry", {}).get("coordinates")
        code = p.get("citycode")
        if not coords or (insee and str(code) != str(insee)):
            continue
        lon, lat = float(coords[0]), float(coords[1])
        x, y = to_l93(np.array([[lon, lat]]))[0]
        out.append(
            AddressHit(
                label=p.get("label", ""),
                lon=lon,
                lat=lat,
                insee=str(code) if code else None,
                x_l93=float(x),
                y_l93=float(y),
            )
        )
    return out
