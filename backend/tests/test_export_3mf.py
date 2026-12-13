import io
import json
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pytest

from cartogen.checks import count_non_manifold_edges
from cartogen.export3mf import write_3mf
from cartogen.schemas import Filament

from ._export_helpers import FILAMENTS, box, sample_scene, unwelded

NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}


def _open(data: bytes):
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None
    return z


def _model(z):
    return ET.fromstring(z.read("3D/3dmodel.model"))


def test_structure_and_parsable_xml():
    scene = sample_scene()
    z = _open(write_3mf("B", scene.parts, FILAMENTS, {}))
    names = set(z.namelist())
    assert {
        "[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model",
        "Metadata/model_settings.config", "Metadata/project_settings.config",
    } <= names
    assert all(i.compress_type == zipfile.ZIP_DEFLATED for i in z.infolist())
    for n in names:
        if n.endswith((".xml", ".model", ".rels")) or n == "Metadata/model_settings.config":
            ET.fromstring(z.read(n))
    json.loads(z.read("Metadata/project_settings.config"))
    root = _model(z)
    assert root.get("unit") == "millimeter"
    meta = {m.get("name"): m.text for m in root.findall("m:metadata", NS)}
    assert "OpenStreetMap" in meta["Copyright"] and "ODbL" in meta["Copyright"]


def test_objects_components_and_ids():
    scene = sample_scene()
    z = _open(write_3mf("B", scene.parts, FILAMENTS, {}))
    root = _model(z)
    objs = root.findall("m:resources/m:object", NS)
    ids = [int(o.get("id")) for o in objs]
    assert len(ids) == len(set(ids)) == 4
    parent = [o for o in objs if o.find("m:components", NS) is not None]
    assert len(parent) == 1
    comp_ids = [int(c.get("objectid")) for c in parent[0].findall("m:components/m:component", NS)]
    assert sorted(comp_ids) == sorted(i for i in ids if i != int(parent[0].get("id")))
    for o in objs:
        if o is not parent[0]:
            assert o.find("m:mesh", NS) is not None
    items = root.findall("m:build/m:item", NS)
    assert [int(i.get("objectid")) for i in items] == [int(parent[0].get("id"))]


def test_meshes_welded_and_manifold():
    scene = sample_scene()  # carte/batiments est une soupe de triangles
    z = _open(write_3mf("B", scene.parts, FILAMENTS, {}))
    root = _model(z)
    for o in root.findall("m:resources/m:object/m:mesh", NS):
        v = np.array([[float(e.get(k)) for k in "xyz"] for e in o.findall("m:vertices/m:vertex", NS)])
        f = np.array([[int(e.get(k)) for k in ("v1", "v2", "v3")]
                      for e in o.findall("m:triangles/m:triangle", NS)])
        assert len(v) == 8 and len(f) == 12
        assert len(np.unique(v, axis=0)) == len(v)
        assert count_non_manifold_edges(v, f) == 0


@pytest.mark.parametrize("fid", ["A", "B", "C"])
def test_centered_on_bed_and_zmin_zero(fid):
    scene = sample_scene()
    z = _open(write_3mf(fid, scene.parts, FILAMENTS, {}))
    root = _model(z)
    t = [float(x) for x in root.find("m:build/m:item", NS).get("transform").split()]
    assert len(t) == 12
    allv = []
    for o in root.findall("m:resources/m:object/m:mesh", NS):
        allv += [[float(e.get(k)) for k in "xyz"] for e in o.findall("m:vertices/m:vertex", NS)]
    v = np.array(allv) + np.array(t[9:12])  # rotation identité
    lo, hi = v.min(axis=0), v.max(axis=0)
    assert (lo[0] + hi[0]) / 2 == pytest.approx(128, abs=1e-4)
    assert (lo[1] + hi[1]) / 2 == pytest.approx(128, abs=1e-4)
    assert lo[2] == pytest.approx(0, abs=1e-5)


def test_extruders_without_gap_and_settings():
    scene = sample_scene()
    z = _open(write_3mf("B", scene.parts, FILAMENTS, {}))
    cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
    parts = cfg.findall("object/part")
    ext = {p.find("metadata[@key='name']").get("value"): int(p.find("metadata[@key='extruder']").get("value"))
           for p in parts}
    assert ext == {"carte/sol": 1, "carte/batiments": 2, "carte/eau": 3}
    ps = json.loads(z.read("Metadata/project_settings.config"))
    assert ps["printer_settings_id"] == "Bambu Lab A1 0.4 nozzle"
    assert ps["layer_height"] == "0.2"
    assert ps["filament_colour"] == ["#FFFFFF", "#0A2989", "#3F8E43"]
    assert ps["filament_type"] == ["PLA", "PLA", "PETG"]
    assert len(ps["filament_settings_id"]) == 3
    # fichier A : un seul filament, slot 1 (pas de trou même si le code est « tardif »)
    zc = _open(write_3mf("C", scene.parts, FILAMENTS, {}))
    cfg = ET.fromstring(zc.read("Metadata/model_settings.config"))
    assert [p.find("metadata[@key='extruder']").get("value") for p in cfg.findall("object/part")] == ["1"]


def test_special_characters_escaped():
    nasty = 'Rose <&> "Saint-Père" \'x\' \x01é'
    p = box("A", nasty, "10401", (10, 10, 1), (0, 0, 0.5))
    fil = [Filament(code="10401", name='Noir <"&>', color="#000000")]
    z = _open(write_3mf("A", [p], fil, {"name": nasty, "Designer": "A&B <c>"}))
    root = _model(z)
    o = root.findall("m:resources/m:object", NS)[0]
    assert o.get("name") == 'Rose <&> "Saint-Père" \'x\' é'
    cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
    assert cfg.find("object/part/metadata[@key='name']").get("value") == o.get("name")
    meta = {m.get("name"): m.text for m in root.findall("m:metadata", NS)}
    assert meta["Designer"] == "A&B <c>"


def test_zmin_nonzero_input_and_errors():
    p = unwelded(box("A", "x", "10401", (10, 10, 2), (5, 5, 7)))
    z = _open(write_3mf("A", [p], FILAMENTS, {}))
    t = [float(x) for x in _model(z).find("m:build/m:item", NS).get("transform").split()]
    assert t[11] == pytest.approx(-6)
    with pytest.raises(ValueError):
        write_3mf("C", [p], FILAMENTS, {})
    with pytest.raises(ValueError):
        write_3mf("A", [p], [], {})
