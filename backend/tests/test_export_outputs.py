import io

import numpy as np
import pytest
import trimesh

from cartogen.filament_slots import assign_slots, summarize_files
from cartogen.glb import glb_node_name, scene_to_glb
from cartogen.preview_png import render_png
from cartogen.quantities import compute_quantities, totals
from cartogen.schemas import Filament
from cartogen.types import Scene

from ._export_helpers import FILAMENTS, box, sample_scene


def test_glb_reload():
    scene = sample_scene()
    data = scene_to_glb(scene, FILAMENTS)
    assert data[:4] == b"glTF"
    loaded = trimesh.load(io.BytesIO(data), file_type="glb")
    assert set(loaded.graph.nodes_geometry) == {glb_node_name(p) for p in scene.parts}
    assert len(loaded.geometry) == len(scene.parts)
    sol = loaded.geometry["B/carte/sol"]
    assert tuple(sol.visual.material.baseColorFactor[:3]) == (255, 255, 255)
    rose = loaded.geometry["C/rose/disque"]
    assert tuple(rose.visual.material.baseColorFactor[:3]) == (0xC1, 0x2E, 0x1F)
    # position d'assemblage conservée (Y-up) : le sol est en z in [0,2] -> y in [0,2]
    b = loaded.bounds
    assert b[0][1] == pytest.approx(0, abs=1e-3) or b[0][1] < 0.01


def test_png_not_empty():
    from PIL import Image

    data = render_png(sample_scene(), FILAMENTS)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    img = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    assert img.shape == (900, 1200, 3)
    bg = img[0, 0]
    assert (np.abs(img.astype(int) - bg.astype(int)).sum(axis=2) > 30).mean() > 0.01
    assert render_png(Scene(parts=[]), FILAMENTS)[:4] == b"\x89PNG"


def test_quantities_exact_cube():
    scene = Scene(parts=[box("B", "carte/sol", "10102", (10, 10, 10), (0, 0, 5))])
    (q,) = compute_quantities(scene, FILAMENTS)
    assert q.volume_mm3 == pytest.approx(1000.0)
    assert q.grams == pytest.approx(1.24)
    assert q.meters == pytest.approx(1000 / (np.pi * 0.875**2) / 1000)
    assert (q.file, q.part, q.filament) == ("B", "carte/sol", "10102")
    g, m = totals([q, q])
    assert g == pytest.approx(2.48) and m == pytest.approx(2 * q.meters)
    petg = Filament(code="P", name="p", color="#000000", type="PETG", density=1.27)
    s2 = Scene(parts=[box("B", "x", "P", (10, 10, 10), (0, 0, 5))])
    assert compute_quantities(s2, [petg])[0].grams == pytest.approx(1.27)
    with pytest.raises(ValueError):
        compute_quantities(s2, FILAMENTS)


def test_slots_no_gap_per_file():
    scene = sample_scene()
    slots = assign_slots(scene.parts)
    assert slots["A"] == {"10401": 1}
    assert slots["B"] == {"10102": 1, "11603": 2, "30503": 3}
    assert slots["C"] == {"13103": 1}
    s = {f.file: f for f in summarize_files(scene.parts)}
    assert s["B"].n_filaments == 3 and not s["B"].over_ams_limit
    assert s["B"].filaments == ["10102", "11603", "30503"]


def test_over_ams_limit():
    codes = ["1", "2", "3", "4", "5"]
    parts = [box("B", f"p{c}", c, (1, 1, 1), (int(c) * 2, 0, 0.5)) for c in codes]
    (s,) = summarize_files(parts)
    assert s.n_filaments == 5 and s.over_ams_limit
    (s4,) = summarize_files(parts[:4])
    assert s4.n_filaments == 4 and not s4.over_ams_limit
