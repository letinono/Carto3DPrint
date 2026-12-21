import math

import numpy as np
import pytest
from shapely.geometry import Point
from shapely.ops import unary_union

from cartogen.checks import count_non_manifold_edges
from cartogen.geometry2d import build_layers_2d, ground_footprint, round_to_layer
from cartogen.relief import Terrain
from cartogen.schemas import Filament
from cartogen.solids import GeometryError, build_scene
from tests._geom_helpers import SQUARE, make_data, make_settings

T = 2.0


def parts_by_name(scene):
    return {p.name: p for p in scene.parts}


@pytest.fixture(scope="module")
def scene():
    return build_scene(make_data(), make_settings())


def test_toutes_les_pieces_manifold(scene):
    assert scene.parts
    for p in scene.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0, p.name


def test_noms_et_fichiers(scene):
    names = parts_by_name(scene)
    assert {"carte/sol", "cadre/fond", "cadre/bordure"} <= set(names)
    assert {n for n in names if n.startswith("rose/")} == {
        "rose/etoile", "rose/cardinaux", "rose/texte"}
    assert {p.file for p in scene.parts} == {"A", "B", "C"}
    assert names["carte/sol"].filament == "10102"
    assert names["carte/11603"].filament == "11603"
    assert names["cadre/fond"].file == "A" and names["rose/texte"].file == "C"


def test_zmin_zero_par_fichier(scene):
    for f in "ABC":
        assert min(p.vertices[:, 2].min() for p in scene.parts if p.file == f) == pytest.approx(0)


def test_fusion_par_filament():
    s = make_settings()
    for ls in s.layers:
        ls.filament = "13504"  # eau, routes, bâtiments : un seul filament non-sol
    sc = build_scene(make_data(), s)
    carte = [p.name for p in sc.parts if p.file == "B"]
    assert sorted(carte) == sorted(["carte/sol", "carte/13504", "carte/13103"])
    # 13103 = bâtiment mis en avant (filament propre) ; les trois couches sont UNE pièce


def test_fusion_avec_le_sol():
    s = make_settings()
    s.layers[0].filament = "10102"  # même filament que le sol
    sc = build_scene(make_data(), s)
    assert "carte/10102" not in parts_by_name(sc)
    assert "carte/11603" not in parts_by_name(sc)


def test_hauteurs_batiments_multiples_de_0_2(scene):
    s = make_settings()
    s.layers[2].filament = "10401"  # bâtiments isolés dans leur pièce
    sc = build_scene(make_data(), s)
    z = np.unique(np.round(parts_by_name(sc)["carte/10401"].vertices[:, 2], 2))
    tops = z[z > T + 0.01]
    assert len(tops)
    for h in tops - T:
        assert math.isclose(h / 0.2, round(h / 0.2), abs_tol=0.03), h


def test_batiment_mis_en_avant_plus_haut():
    sc = build_scene(make_data(), make_settings())
    hl = parts_by_name(sc)["carte/13103"].vertices[:, 2].max()
    others = max(p.vertices[:, 2].max() for p in sc.parts if p.file == "B" and p.name != "carte/13103")
    # référence = le plus haut des voisins (8 m), pas le plus haut de la commune (11 m)
    expected = others - round_to_layer(11 * 0.15) + round_to_layer(8 * 0.15) + 2.0
    assert hl == pytest.approx(expected, abs=0.05)


def test_recouvrement_en_z_et_lateral():
    s = make_settings()
    sc = build_scene(make_data(), s)
    lay = build_layers_2d(make_data(), s)
    water = parts_by_name(sc)["carte/11603"]
    d = 0.6
    assert water.vertices[:, 2].min() == pytest.approx(T - d - 0.05, abs=0.01)
    assert water.vertices[:, 2].max() == pytest.approx(T, abs=0.01)  # affleurant
    # poche érodée de 0,05 : les sommets du sol, sous le niveau haut, dans la zone d'eau,
    # sont à ~0,05 mm à l'intérieur de son contour
    region = unary_union([f.geom for f in lay.layers["water"]])
    sol = parts_by_name(sc)["carte/sol"].vertices
    sel = sol[(sol[:, 2] > 1.3) & (sol[:, 2] < 2.05)]
    pts = [Point(x, y) for x, y, _ in sel]
    inside = [p.distance(region.exterior if region.geom_type == "Polygon" else region.boundary)
              for p in pts if region.contains(p)]
    assert inside and min(inside) == pytest.approx(0.05, abs=0.02)


def test_encastrement_petg_sur_pla():
    s = make_settings()
    s.filaments.append(Filament(code="99999", name="PETG", color="#00AA00", type="PETG"))
    s.layers[0].filament = "99999"
    s.layers[0].depth_mm = 0.2
    sc = build_scene(make_data(), s)
    assert parts_by_name(sc)["carte/99999"].vertices[:, 2].min() == pytest.approx(
        T - 0.6 - 0.05, abs=0.01)


def test_jeu_logement_cadre():
    s = make_settings()
    data = make_data()
    sc = build_scene(data, s)
    foot = ground_footprint(build_layers_2d(data, s), s)
    fond = parts_by_name(sc)["cadre/fond"].vertices
    d = [foot.distance(Point(x, y)) for x, y, _ in fond[::7]]
    assert min(d) >= s.frame.clearance_mm - 0.01
    assert min(d) <= s.frame.clearance_mm + 0.01  # le logement existe, jeu = 0,25


def test_bordure_sans_liseré_et_hauteur():
    s = make_settings()
    data = make_data()
    sc = build_scene(data, s)
    foot = ground_footprint(build_layers_2d(data, s), s)
    b = parts_by_name(sc)["cadre/bordure"].vertices
    assert b[:, 2].max() == pytest.approx(T + s.frame.border_height_mm, abs=0.01)
    # au-dessus du sol, la face intérieure de la bordure touche l'emprise de la carte (pas de jeu)
    hi = b[b[:, 2] > T + 0.1]
    assert hi[:, 0].min() < foot.bounds[0] - 1.9  # extérieur
    inner_x = hi[np.isclose(hi[:, 0], foot.bounds[0], atol=1e-3)]
    assert len(inner_x) > 0


def test_cadre_minimal_moins_de_matiere_et_desactive():
    data, s = make_data(), make_settings()
    full = build_scene(data, s)
    s2 = make_settings()
    s2.frame.minimal_material = True
    mini = build_scene(data, s2)

    def area(sc, name):
        v = parts_by_name(sc)[name]
        tri = v.vertices[v.faces]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        return np.abs(n[:, 2]).sum() / 2

    assert area(mini, "cadre/fond") < area(full, "cadre/fond")
    for p in mini.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0
    s3 = make_settings()
    s3.frame.enabled = False
    assert not [p for p in build_scene(data, s3).parts if p.file == "A"]


def test_rose_dans_la_carte_et_sans_rose():
    s = make_settings()
    sc = build_scene(make_data(SQUARE), s)
    assert {p.file for p in sc.parts} == {"A", "B", "C"}
    for p in sc.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0, p.name
    s.rose.enabled = False
    assert not [p for p in build_scene(make_data(), s).parts if p.file == "C"]


def test_modes_recessed_et_raised_et_flush():
    s = make_settings()
    s.layers[0].mode = "recessed"
    s.layers[1].mode = "flush"
    s.layers[1].width_mm = 1.0
    s.layers[0].depth_mm = 0.4
    sc = build_scene(make_data(), s)
    water = parts_by_name(sc)["carte/11603"]
    assert water.vertices[:, 2].max() == pytest.approx(T - 0.4, abs=0.01)
    for p in sc.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0, p.name


def test_relief():
    data, s = make_data(), make_settings()
    s.map.relief = True
    s.map.vertical_exaggeration = 2.0
    terr = Terrain(T, lambda xy: 100 + xy[:, 0] * 0.05)  # 100 m de dénivelé sur 2 km
    sc = build_scene(data, s, terr)
    sol = parts_by_name(sc)["carte/sol"]
    assert sol.vertices[:, 2].max() > T + 0.5
    for p in sc.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0, p.name


def test_relief_sans_altitudes_avertit():
    s = make_settings()
    s.map.relief = True
    sc = build_scene(make_data(), s)
    assert any("Relief" in w for w in sc.warnings)


def test_geometry_error_definie():
    assert issubclass(GeometryError, RuntimeError)


@pytest.mark.parametrize("cy", [-100.0, -160.0])  # à cheval sur la carte, puis en dehors
def test_rose_manuelle_hors_carte_cadre_agrandi(cy):
    s = make_settings()
    s.rose.placement = "manual"
    s.rose.manual_xy_mm = (0.0, cy)
    data = make_data(SQUARE)
    sc = build_scene(data, s)
    assert sc.rose_target == "frame"
    by = parts_by_name(sc)
    for p in sc.parts:
        assert count_non_manifold_edges(p.vertices, p.faces) == 0, p.name
    rose = np.vstack([p.vertices for p in sc.parts if p.file == "C"])
    fond = by["cadre/fond"].vertices
    # le cadre englobe la rose (avec la bordure autour)
    assert fond[:, 1].min() < rose[:, 1].min() - 1.0
    assert by["cadre/bordure"].vertices[:, 1].min() < rose[:, 1].min() - 1.0
    # la carte ne passe pas sous la rose
    sol = by["carte/sol"].vertices
    x0, y0, x1, y1 = rose[:, 0].min(), rose[:, 1].min(), rose[:, 0].max(), rose[:, 1].max()
    inside = (sol[:, 0] > x0) & (sol[:, 0] < x1) & (sol[:, 1] > y0) & (sol[:, 1] < y1)
    assert not inside.any()
