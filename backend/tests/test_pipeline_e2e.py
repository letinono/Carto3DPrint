"""Bout en bout hors réseau : fixture OSM figée -> 3MF, GLB, PNG."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from cartogen import pipeline
from cartogen.api import app
from cartogen.osm import parse_overpass
from cartogen.schemas import Settings


@pytest.fixture
def client(boundary_json, data_json, tmp_path, monkeypatch):
    monkeypatch.setenv("CARTOGEN_OUTPUT_DIR", str(tmp_path / "out"))
    data = parse_overpass(boundary_json, data_json, "00000")
    monkeypatch.setitem(pipeline._MEMORY, "00000", data)
    return TestClient(app)


def test_load_and_defaults(client):
    r = client.post("/api/load/00000")
    assert r.status_code == 200
    ids = {layer["id"] for layer in r.json()["layers"]}
    assert "buildings" in ids


def test_preview2d(client):
    r = client.post("/api/preview2d", json=Settings(insee="00000").model_dump())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["layers"] and body["rose_box"]


def test_generate_full(client):
    r = client.post("/api/generate", json=Settings(insee="00000", commune_name="Test").model_dump())
    assert r.status_code == 200, r.text
    body = r.json()
    assert all(v == 0 for v in body["non_manifold_edges"].values())
    assert body["total_grams"] > 0
    for url in body["files_urls"].values():
        z = client.get(url)
        assert z.status_code == 200
        names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
        assert "3D/3dmodel.model" in names and "Metadata/model_settings.config" in names
    assert client.get(body["glb_url"]).content[:4] == b"glTF"
    assert client.get(body["png_url"]).content[:4] == b"\x89PNG"


def test_unknown_filament(client):
    s = Settings(insee="00000")
    s.map.ground_filament = "99999"
    assert client.post("/api/generate", json=s.model_dump()).status_code == 422


def test_job_path_traversal(client):
    assert client.get("/api/jobs/abc/..%2Fx").status_code in (400, 404)


def test_bornes_refusees(client):
    s = Settings(insee="00000").model_dump()
    s["map"]["layer_height_mm"] = 0
    assert client.post("/api/preview2d", json=s).status_code == 422
    s = Settings(insee="00000").model_dump()
    s["filaments"][0]["color"] = "rouge"
    assert client.post("/api/preview2d", json=s).status_code == 422


def test_nom_de_job_refuse(client):
    assert client.get("/api/jobs/abcdef123456/secret.txt").status_code == 400
    assert client.get("/api/jobs/abcdef123456/scene.glb").status_code == 404


def test_purge_jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTOGEN_OUTPUT_DIR", str(tmp_path))
    for i in range(8):
        (tmp_path / f"{i:012x}").mkdir()
    pipeline.purge_jobs(3)
    assert len(list(tmp_path.iterdir())) == 3


def test_import_requete(client):
    r = client.get("/api/import/99999/query")
    assert r.status_code == 200
    body = r.json()
    assert '"ref:INSEE"="99999"' in body["query"]
    assert body["overpass_turbo_url"].startswith("https://overpass-turbo.eu/")
    assert client.get("/api/import/..%2Fx/query").status_code in (404, 422)


def test_import_fichier_api(client, boundary_json, data_json, monkeypatch):
    monkeypatch.setattr(pipeline, "_MEMORY", dict(pipeline._MEMORY))
    fichier = {"elements": boundary_json["elements"] + data_json["elements"]}
    r = client.post("/api/import/99999", content=json.dumps(fichier))
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Exemple-sur-Test" and r.json()["layers"]
    assert "99999" in pipeline._MEMORY
    # Fichier d'une autre commune : erreur 422 lisible.
    r = client.post("/api/import/12345", content=json.dumps(fichier))
    assert r.status_code == 422 and "INSEE 12345" in r.json()["detail"]
    r = client.post("/api/import/99999", content=b"<osm/>")
    assert r.status_code == 422 and "JSON" in r.json()["detail"]


def test_couches_2d_en_cache_entre_apercu_et_generation(client, monkeypatch):
    """L'aperçu puis la génération (ou un aperçu qui ne change que la rose) ne recalculent pas
    les couches 2D ; un réglage de la carte les recalcule."""
    monkeypatch.setattr(pipeline, "_LAYERS_CACHE", {})
    calls = []
    real = pipeline.build_layers_2d
    monkeypatch.setattr(pipeline, "build_layers_2d", lambda d, s: calls.append(1) or real(d, s))
    s = Settings(insee="00000", commune_name="Test")
    assert client.post("/api/preview2d", json=s.model_dump()).status_code == 200
    s.rose.size_mm = 25
    assert client.post("/api/preview2d", json=s.model_dump()).status_code == 200
    assert client.post("/api/generate", json=s.model_dump()).status_code == 200
    assert len(calls) == 1
    s.map.building_dilation_mm = 0.2
    assert client.post("/api/preview2d", json=s.model_dump()).status_code == 200
    assert len(calls) == 2


def test_batiment_au_point(client):
    # way/102 et way/103 sont voisins : chaque point tombe dans le bon, d'après les contours OSM
    r = client.get("/api/building_at/00000", params={"x": 700152, "y": 6600106})
    assert r.status_code == 200 and r.json() == {"osm_id": "way/102", "distance_m": 0.0}
    r = client.get("/api/building_at/00000", params={"x": 700189, "y": 6600109})
    assert r.json()["osm_id"] == "way/103"
    # dans la rue, à quelques mètres : le bâtiment le plus proche
    near = client.get("/api/building_at/00000", params={"x": 700152, "y": 6600125}).json()
    assert near["osm_id"] == "way/102" and 0 < near["distance_m"] < 30
    # trop loin
    r = client.get("/api/building_at/00000", params={"x": 700152, "y": 6600400})
    assert r.json()["osm_id"] is None
    assert client.get("/api/building_at/00000",
                      params={"x": 0, "y": 0, "max_dist_m": 0}).status_code == 422
