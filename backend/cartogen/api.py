"""API FastAPI de Cartogen."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import osm, pipeline
from .errors import DataError
from .geocode import search_address, search_communes
from .schemas import (
    DEFAULT_FILAMENTS,
    AddressHit,
    BuildingHit,
    CommuneInfo,
    CommuneSuggestion,
    Filament,
    GenerateResponse,
    ImportQuery,
    Preview2D,
    Settings,
)
from .solids import GeometryError

log = logging.getLogger("cartogen")
JOB_RE = re.compile(r"^[0-9a-f]{12}$")
MAX_IMPORT_OCTETS = 500 * 1024 * 1024  # un export de grande ville pèse quelques centaines de Mo
JOB_FILES = {"A_cadre.3mf", "B_carte.3mf", "C_rose.3mf", "scene.glb", "preview.png"}

app = FastAPI(title="Cartogen", version="0.1.0")


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except (DataError, pipeline.PipelineError, GeometryError) as e:
        raise HTTPException(422 if not isinstance(e, DataError) else 502, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        log.exception("Erreur inattendue")
        raise HTTPException(500, f"Erreur interne ({type(e).__name__}). Voir les journaux.") from e


@app.get("/api/communes", response_model=list[CommuneSuggestion])
def communes(q: str):
    return _guard(search_communes, q)


@app.get("/api/addresses", response_model=list[AddressHit])
def addresses(q: str, insee: str | None = None):
    return _guard(search_address, q, insee)


@app.get("/api/building_at/{insee}", response_model=BuildingHit)
def building_at(insee: str, x: float, y: float, max_dist_m: float = 30.0):
    """Bâtiment au point (x, y) en Lambert 93 (commune déjà chargée)."""
    return _guard(pipeline.building_at, insee, x, y, max_dist_m)


@app.post("/api/load/{insee}", response_model=CommuneInfo)
def load(insee: str, force: bool = False):
    return _guard(pipeline.commune_info, insee, force)


@app.get("/api/import/{insee}/query", response_model=ImportQuery)
def import_query(insee: str):
    if not (insee.isalnum() and 4 <= len(insee) <= 5):
        raise HTTPException(422, f"Code INSEE invalide : {insee!r}.")
    turbo, downloads = osm.import_links(insee)
    return ImportQuery(
        insee=insee, query=osm.query_import(insee), overpass_turbo_url=turbo,
        download_urls=downloads)


@app.post("/api/import/{insee}", response_model=CommuneInfo)
async def import_file(insee: str, request: Request):
    """Corps de la requête : le fichier JSON Overpass brut."""
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_IMPORT_OCTETS:
            raise HTTPException(413, "Fichier trop volumineux (500 Mo maximum).")
    try:
        raw = json.loads(bytes(buf))
    except ValueError:
        raise HTTPException(422, "Le fichier n'est pas un JSON valide.") from None
    del buf

    def run():
        try:
            return _guard(pipeline.import_commune_file, insee, raw)
        except HTTPException as e:
            if e.status_code == 502:  # DataError : ici, c'est le fichier qui est en cause
                raise HTTPException(422, e.detail) from e
            raise

    return await run_in_threadpool(run)


@app.get("/api/filaments/defaults", response_model=list[Filament])
def filament_defaults():
    return DEFAULT_FILAMENTS


@app.post("/api/preview2d", response_model=Preview2D)
def preview2d(settings: Settings):
    return _guard(pipeline.preview2d, settings)


@app.post("/api/generate", response_model=GenerateResponse)
def generate(settings: Settings):
    return _guard(pipeline.generate, settings)


@app.get("/api/jobs/{job_id}/{name}")
def job_file(job_id: str, name: str):
    if not JOB_RE.match(job_id) or name not in JOB_FILES:
        raise HTTPException(400, "Nom invalide")
    if name == "preview.png":
        _guard(pipeline.wait_preview_png, job_id)
    p = pipeline.output_dir() / job_id / name
    if not p.is_file():
        raise HTTPException(404, "Fichier introuvable")
    return FileResponse(p, filename=name)


_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="frontend")
