"""Altimétrie IGN (RGE ALTI) par lots, avec cache disque."""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable

import httpx
import numpy as np

from .errors import DataError
from .osm import cache_dir

URL = "https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json"
RESOURCE = "ign_rge_alti_wld"
NODATA = -99999.0
TIMEOUT = httpx.Timeout(90.0, connect=10.0)
ESSAIS = 3

# (lons, lats) -> liste d'altitudes ; injectable pour les tests.
Fetcher = Callable[[list[float], list[float]], list[float]]


def _http_fetch(lons: list[float], lats: list[float]) -> list[float]:
    body = {
        "lon": "|".join(f"{v:.6f}" for v in lons),
        "lat": "|".join(f"{v:.6f}" for v in lats),
        "resource": RESOURCE,
        "zonly": "true",
    }
    erreur: Exception | None = None
    for essai in range(ESSAIS):
        if essai:
            time.sleep(2.0 * essai)
        try:
            with httpx.Client(timeout=TIMEOUT) as c:
                r = c.post(URL, json=body)  # corps JSON : le POST « formulaire » renvoie 500
                r.raise_for_status()
                return list(r.json()["elevations"])
        except httpx.HTTPError as e:
            erreur = e
        except (ValueError, KeyError) as e:
            raise DataError("Réponse du service d'altimétrie IGN illisible.") from e
    raise DataError(f"Service d'altimétrie IGN indisponible ({type(erreur).__name__}).") from erreur


def _cache_file(lons: list[float], lats: list[float]):
    h = hashlib.sha1()
    h.update(RESOURCE.encode())
    h.update(",".join(f"{a:.6f},{b:.6f}" for a, b in zip(lons, lats, strict=True)).encode())
    return cache_dir() / "elevation" / f"{h.hexdigest()}.json"


def fill_nodata(z: np.ndarray) -> np.ndarray:
    """Remplace les -99999 par interpolation linéaire (indice) ou valeur voisine."""
    z = z.astype(float).copy()
    bad = (z <= NODATA + 1) | ~np.isfinite(z)
    if not bad.any():
        return z
    if bad.all():
        raise DataError("Aucune altitude valide renvoyée par l'IGN pour cette zone.")
    idx = np.arange(len(z))
    z[bad] = np.interp(idx[bad], idx[~bad], z[~bad])
    return z


def fetch_elevations(
    lonlat: np.ndarray, batch: int = 2500, fetch: Fetcher | None = None
) -> np.ndarray:
    """Altitudes (m) pour des points (n,2) lon/lat ; lots de `batch` (≤ 5000), cache disque."""
    pts = np.asarray(lonlat, dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 2:
        raise ValueError("attendu : tableau (n, 2) de (lon, lat)")
    if not 1 <= batch <= 5000:
        raise ValueError("batch doit être entre 1 et 5000")
    fetch = fetch or _http_fetch
    out: list[float] = []
    for i in range(0, len(pts), batch):
        chunk = pts[i : i + batch]
        lons = [round(float(v), 6) for v in chunk[:, 0]]
        lats = [round(float(v), 6) for v in chunk[:, 1]]
        f = _cache_file(lons, lats)
        z: list[float] | None = None
        if f.exists():
            try:
                z = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                z = None
        if z is None or len(z) != len(chunk):
            z = fetch(lons, lats)
            if len(z) != len(chunk):
                raise DataError("L'IGN a renvoyé un nombre d'altitudes inattendu.")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(z), encoding="utf-8")
        out.extend(z)
    if not out:
        return np.zeros(0)
    return fill_nodata(np.array(out, dtype=float))
