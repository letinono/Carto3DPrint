"""Orchestration : chargement de commune, aperçu 2D et génération complète."""
from __future__ import annotations

import json
import logging
import os
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from copy import copy
from pathlib import Path

import numpy as np
from shapely.geometry import Point, mapping

from .checks import count_non_manifold_edges
from .elevation import fetch_elevations
from .errors import DataError
from .export3mf import write_3mf
from .filament_slots import assign_slots, summarize_files
from .geometry2d import BUILDING_LAYER, build_layers_2d, ground_footprint, map_frame
from .glb import glb_node_name, scene_to_glb
from .layers_osm import LAYER_CATALOG
from .osm import import_commune, load_commune
from .preview_png import render_png
from .projection import to_lonlat
from .quantities import compute_quantities, totals
from .relief import Terrain
from .rose import apply_rose_zone, place_rose, rose_clears_map, rose_footprint
from .schemas import (
    BuildingHit,
    CommuneInfo,
    GenerateResponse,
    GeoJSONFeature,
    LayerGeoJSON,
    LayerInfo,
    LayerSetting,
    PartInfo,
    Preview2D,
    Settings,
)
from .solids import GeometryError, build_scene, frame_outline
from .types import CommuneData, Layers2D, PartMesh, Scene

ATTRIBUTION = "© les contributeurs OpenStreetMap, ODbL"
_GROUP_FILAMENT = {"roads": "10401", "rail": "10401", "water": "11603", "vegetation": "30503"}
_MEMORY: dict[str, CommuneData] = {}
_LAYERS_CACHE: dict[tuple, tuple[CommuneData, Layers2D]] = {}
MAX_LAYERS_EN_CACHE = 4
log = logging.getLogger("cartogen")
# L'aperçu PNG ne sert qu'au téléchargement : il est calculé en tâche de fond après la réponse
# de /api/generate, et `wait_preview_png` attend la fin du calcul si on le demande trop tôt.
_PNG_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cartogen-png")
_PNG_JOBS: dict[str, Future] = {}


class PipelineError(RuntimeError):
    pass


def output_dir() -> Path:
    d = Path(os.environ.get("CARTOGEN_OUTPUT_DIR", "output"))
    d.mkdir(parents=True, exist_ok=True)
    return d


MAX_COMMUNES_EN_MEMOIRE = 3
MAX_JOBS = 5


def _remember(insee: str, data: CommuneData) -> None:
    _MEMORY.pop(insee, None)
    _MEMORY[insee] = data  # plus récent en dernier
    while len(_MEMORY) > MAX_COMMUNES_EN_MEMOIRE:
        _MEMORY.pop(next(iter(_MEMORY)))


def get_commune(insee: str, force: bool = False) -> CommuneData:
    if force or insee not in _MEMORY:
        _remember(insee, load_commune(insee, force=force))
    else:
        _remember(insee, _MEMORY[insee])
    return _MEMORY[insee]


def purge_jobs(keep: int = MAX_JOBS) -> None:
    """Ne garde que les `keep` dossiers de génération les plus récents."""
    import shutil

    dirs = sorted((d for d in output_dir().iterdir() if d.is_dir()),
                  key=lambda d: d.stat().st_mtime, reverse=True)
    for d in dirs[keep:]:
        shutil.rmtree(d, ignore_errors=True)


def commune_info(insee: str, force: bool = False) -> CommuneInfo:
    return _info(insee, get_commune(insee, force))


def building_at(insee: str, x_l93: float, y_l93: float, max_dist_m: float = 30.0) -> BuildingHit:
    """Bâtiment OSM au point (Lambert 93), d'après les contours réels (non dilatés) : en
    centre-ville, les emprises élargies pour l'impression se recouvrent et l'aperçu 2D ne
    permet pas de départager des maisons mitoyennes."""
    if not (0 < max_dist_m <= 2000):
        raise ValueError("max_dist_m doit être compris entre 0 et 2000 m")
    data = get_commune(insee)
    pt = Point(x_l93, y_l93)
    best: tuple[float, float, str] | None = None
    for f in data.features.get(BUILDING_LAYER, []):
        osm_id = f.props.get("osm_id")
        if osm_id is None or f.geom.is_empty:
            continue
        d = f.geom.distance(pt)
        if d > max_dist_m:
            continue
        # à égalité (point dans plusieurs bâtiments superposés), le plus petit gagne
        key = (d, f.geom.area, str(osm_id))
        if best is None or key < best:
            best = key
    if best is None:
        return BuildingHit(osm_id=None)
    return BuildingHit(osm_id=best[2], distance_m=round(best[0], 2))


def import_commune_file(insee: str, raw: object) -> CommuneInfo:
    """Importe un JSON Overpass fourni par l'utilisateur (remplace le cache de la commune)."""
    data = import_commune(insee, raw)
    _remember(insee, data)
    return _info(insee, data)


def _info(insee: str, data: CommuneData) -> CommuneInfo:
    x0, y0, x1, y1 = data.boundary.bounds
    layers = []
    for lid, d in LAYER_CATALOG.items():
        n = len(data.features.get(lid, []))
        if n:
            layers.append(LayerInfo(
                id=lid, label=d.label, group=d.group, count=n, default_color=d.color,
                default_mode=d.mode, default_priority=d.priority,
                default_width_mm=d.width_mm, is_line=d.is_line))
    return CommuneInfo(
        insee=insee, name=data.name, center_lonlat=data.center_lonlat,
        width_m=x1 - x0, height_m=y1 - y0, layers=layers, from_cache=data.from_cache,
        warning=data.warning,
        attribution=ATTRIBUTION)


def _complete(settings: Settings, data: CommuneData) -> Settings:
    """Complète les couches absentes avec les défauts du catalogue."""
    s = settings.model_copy(deep=True)
    have = {ls.id for ls in s.layers}
    for lid, d in LAYER_CATALOG.items():
        if lid in have or not data.features.get(lid):
            continue
        fil = s.map.building_filament if lid == "buildings" else _GROUP_FILAMENT.get(d.group, "13504")
        s.layers.append(LayerSetting(
            id=lid, filament=fil, mode=d.mode, priority=d.priority, width_mm=d.width_mm))
    codes = {f.code for f in s.filaments}
    used = {s.map.ground_filament, s.frame.filament, s.rose.filament, s.highlight.filament,
            *(ls.filament for ls in s.layers if ls.enabled)}
    missing = sorted(used - codes)
    if missing:
        raise PipelineError(f"Filament(s) inconnu(s) : {', '.join(missing)}")
    return s


def _layers_2d(data: CommuneData, s: Settings) -> Layers2D:
    """`build_layers_2d` avec cache : l'aperçu 2D et la génération qui suit, ou deux aperçus
    qui ne diffèrent que par le cadre, la rose ou les filaments, ne recalculent pas les couches
    (l'étape la plus longue de l'aperçu sur une grande commune)."""
    key = (id(data), s.map.model_dump_json(), s.highlight.model_dump_json(),
           json.dumps([ls.model_dump() for ls in s.layers], sort_keys=True))
    hit = _LAYERS_CACHE.pop(key, None)
    if hit is None or hit[0] is not data:
        hit = (data, build_layers_2d(data, s))
    _LAYERS_CACHE[key] = hit  # plus récent en dernier
    while len(_LAYERS_CACHE) > MAX_LAYERS_EN_CACHE:
        _LAYERS_CACHE.pop(next(iter(_LAYERS_CACHE)))
    lay = hit[1]
    # copie superficielle : les appelants ne modifient pas les géométries, seulement les listes
    return Layers2D(lay.boundary, lay.scale, {k: list(v) for k, v in lay.layers.items()},
                    list(lay.warnings))


def preview2d(settings: Settings) -> Preview2D:
    data = get_commune(settings.insee)
    s = _complete(settings, data)
    layers = _layers_2d(data, s)
    warnings = list(layers.warnings)
    rose_box = rose_center = None
    footprint = ground_footprint(layers, s)
    pl = None
    if s.rose.enabled:
        pl = place_rose(layers, s, s.rose.text or s.commune_name or data.name)
        warnings.extend(pl.warnings)
        rose_box, rose_center = mapping(pl.box), pl.center
        if rose_clears_map(footprint, pl):
            layers = apply_rose_zone(layers, pl.box)
        footprint, w = rose_footprint(footprint, pl)
        warnings.extend(w)
    outline = frame_outline(footprint, s, pl.box if pl and pl.target == "frame" else None)
    out = []
    for lid, feats in layers.layers.items():
        out.append(LayerGeoJSON(id=lid, features=[
            GeoJSONFeature(
                geometry=mapping(f.geom.simplify(0.02)),
                properties={k: v for k, v in f.props.items()
                            if k in ("osm_id", "height_m", "height_mm", "highlight", "name")})
            for f in feats if not f.geom.is_empty]))
    x0, y0, x1, y1 = layers.boundary.bounds
    return Preview2D(
        boundary=mapping(layers.boundary), scale_mm_per_m=layers.scale, size_mm=(x1 - x0, y1 - y0),
        layers=out, frame_outline=mapping(outline) if outline is not None else None,
        rose_box=rose_box, rose_center=rose_center,
        origin_l93=map_frame(data.boundary, s.map.max_size_mm)[1], warnings=warnings)


def _terrain(data: CommuneData, s: Settings) -> Terrain | None:
    if not s.map.relief:
        return None

    def elev(xy_l93: np.ndarray) -> np.ndarray:
        return fetch_elevations(to_lonlat(np.asarray(xy_l93, dtype=float)))

    return Terrain(s.map.ground_thickness_mm, elevation_fn=elev,
                   vertical_exaggeration=s.map.vertical_exaggeration)


def _assembled(scene: Scene, s: Settings) -> Scene:
    """Copie pour l'aperçu : les pièces C sont relevées à la hauteur de leur logement."""
    parts: list[PartMesh] = []
    frame_hosts = any(p.file == "A" for p in scene.parts)
    for p in scene.parts:
        q = copy(p)
        if p.file == "C":
            zc = float(p.vertices[:, 2].max())  # épaisseur de la pièce (z min = 0)
            rose_in_frame = frame_hosts and scene.rose_target == "frame"
            top = s.frame.base_thickness_mm if rose_in_frame else s.map.ground_thickness_mm
            q.vertices = p.vertices + np.array([0.0, 0.0, top - zc])
        parts.append(q)
    return Scene(parts=parts, warnings=scene.warnings, rose_target=scene.rose_target)


def generate(settings: Settings) -> GenerateResponse:
    data = get_commune(settings.insee)
    s = _complete(settings, data)
    scene = build_scene(data, s, _terrain(data, s), layers=_layers_2d(data, s))
    # contrôle manifold, une seule fois, sur les maillages tels qu'exportés (soudés)
    nm = {f"{p.file}/{p.name}": count_non_manifold_edges(*_welded(p)) for p in scene.parts}
    bad = {k: v for k, v in nm.items() if v}
    if bad:
        raise GeometryError(f"Arêtes non manifold détectées : {bad}")

    purge_jobs(MAX_JOBS - 1)
    job = uuid.uuid4().hex[:12]
    jd = output_dir() / job
    jd.mkdir(parents=True, exist_ok=True)
    labels = {"A": "cadre", "B": "carte", "C": "rose"}
    credit = ATTRIBUTION + (" ; altimétrie © IGN (RGE ALTI, Licence Ouverte)" if s.map.relief else "")
    meta = {"Copyright": credit, "Title": f"Cartogen {s.commune_name or data.name}"}
    files_urls = {}
    for fid in "ABC":
        if any(p.file == fid and len(p.faces) for p in scene.parts):
            name = f"{fid}_{labels[fid]}.3mf"
            (jd / name).write_bytes(write_3mf(fid, scene.parts, s.filaments, {**meta, "name": labels[fid]}))
            files_urls[fid] = f"/api/jobs/{job}/{name}"
    asm = _assembled(scene, s)
    (jd / "scene.glb").write_bytes(scene_to_glb(asm, s.filaments))
    _submit_png(job, jd / "preview.png", asm, s.filaments)

    slots = assign_slots(scene.parts)
    colors = {f.code: f.color for f in s.filaments}
    parts = [PartInfo(file=p.file, name=p.name, filament=p.filament, color=colors[p.filament],
                      slot=slots[p.file][p.filament], glb_node=glb_node_name(p))
             for p in scene.parts if len(p.faces)]
    q = compute_quantities(scene, s.filaments)
    g, m = totals(q)
    files = summarize_files(scene.parts)
    warnings = list(scene.warnings)
    for f in files:
        if f.over_ams_limit:
            warnings.append(f"Fichier {f.file} : {f.n_filaments} filaments (> 4, AMS lite)")
    return GenerateResponse(
        job_id=job, parts=parts, files=files, quantities=q, total_grams=g, total_meters=m,
        glb_url=f"/api/jobs/{job}/scene.glb", png_url=f"/api/jobs/{job}/preview.png",
        files_urls=files_urls, warnings=warnings, non_manifold_edges=nm, attribution=ATTRIBUTION)


def _render_png_file(path: Path, scene: Scene, filaments) -> None:
    try:
        path.write_bytes(render_png(scene, filaments))
    except Exception:
        log.exception("Échec du rendu de l'aperçu PNG")
        raise


def _submit_png(job: str, path: Path, scene: Scene, filaments) -> None:
    _PNG_JOBS[job] = _PNG_EXECUTOR.submit(_render_png_file, path, scene, list(filaments))
    while len(_PNG_JOBS) > MAX_JOBS:
        _PNG_JOBS.pop(next(iter(_PNG_JOBS)))


def wait_preview_png(job: str, timeout: float = 120.0) -> None:
    """Attend la fin du rendu en tâche de fond de l'aperçu PNG du job (s'il est en cours)."""
    fut = _PNG_JOBS.get(job)
    if fut is not None:
        fut.result(timeout=timeout)


def _welded(p: PartMesh):
    from .export3mf import weld_mesh
    return weld_mesh(p.vertices, p.faces)


__all__ = ["DataError", "PipelineError", "commune_info", "generate", "output_dir", "preview2d",
           "wait_preview_png"]
