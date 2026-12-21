import math

import pytest
from shapely.geometry import LineString, Point, Polygon, box

from cartogen.geometry2d import build_layers_2d, clean_polygons, round_to_layer
from cartogen.schemas import LayerSetting
from cartogen.types import Feature
from tests._geom_helpers import SQUARE, make_data, make_settings


def _union(feats):
    from shapely.ops import unary_union
    return unary_union([f.geom for f in feats]) if feats else Polygon()


def test_echelle_centrage_nord():
    data = make_data()
    s = make_settings()
    lay = build_layers_2d(data, s)
    minx, miny, maxx, maxy = lay.boundary.bounds
    assert math.isclose(max(maxx - minx, maxy - miny), s.map.max_size_mm)
    assert math.isclose((minx + maxx) / 2, 0, abs_tol=1e-6)
    assert math.isclose((miny + maxy) / 2, 0, abs_tol=1e-6)
    assert lay.scale == s.map.max_size_mm / 1150  # 1150 m = plus grand côté
    # Y nord, pas de miroir : le sommet (500, 1000) est le point le plus au nord
    ys = [c[1] for c in lay.boundary.exterior.coords]
    top = max(lay.boundary.exterior.coords, key=lambda c: c[1])
    assert top[1] == max(ys)
    assert math.isclose(top[0], (500 - 525) * lay.scale, abs_tol=1e-6)


def test_fragments_et_ouverture_fermeture():
    data = make_data(SQUARE)
    s = make_settings()
    sc = s.map.max_size_mm / 1000  # mm par m
    nozzle = s.map.nozzle_mm
    big = box(100, 100, 300, 300)
    dust = box(500, 500, 500 + 0.2 / sc, 500 + 0.2 / sc)  # 0,2 mm de côté < buse
    thin = box(600, 100, 600 + 0.2 / sc, 400)  # languette 0,2 mm de large
    # deux blocs séparés d'un interstice de 0,2 mm (< buse) : doivent fusionner
    a = box(100, 600, 300, 800)
    b = box(300 + 0.2 / sc, 600, 500, 800)
    data.features["water"] = [Feature(g, {}) for g in (big, dust, thin, a, b)]
    data.features["roads"] = []
    data.features["buildings"] = []
    lay = build_layers_2d(data, s)
    polys = [f.geom for f in lay.layers["water"]]
    assert len(polys) == 2  # gros bloc + bloc fusionné
    assert all(p.area >= nozzle**2 for p in polys)
    merged = max(polys, key=lambda p: p.bounds[2] - p.bounds[0])
    assert merged.bounds[2] - merged.bounds[0] > 0.9 * 400 * sc


def test_clean_polygons_direct():
    nozzle = 0.4
    spike = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]).union(box(10, 4.9, 15, 5.1))
    out = clean_polygons(spike, nozzle)
    assert out.bounds[2] < 10.3  # le fil de 0,2 mm a disparu
    gap = box(0, 0, 5, 5).union(box(5.2, 0, 10, 5))
    assert clean_polygons(gap, nozzle).geom_type == "Polygon"  # interstice < buse comblé


def test_priorites_pas_de_recouvrement():
    data = make_data(SQUARE)
    s = make_settings()
    data.features["water"] = [Feature(box(0, 400, 1000, 600), {})]
    data.features["roads"] = [Feature(LineString([(0, 500), (1000, 500)]), {})]
    lay = build_layers_2d(data, s)
    assert list(lay.layers)[:3] == ["water", "roads", "buildings"]  # ordre = priorité croissante
    water, road = _union(lay.layers["water"]), _union(lay.layers["roads"])
    assert road.area > 0 and water.area > 0
    assert water.intersection(road).area < 1e-6
    # inverser les priorités inverse le résultat
    for ls in s.layers:
        ls.priority = {"water": 5, "roads": 1, "buildings": 0}[ls.id]
    lay2 = build_layers_2d(data, s)
    assert list(lay2.layers)[:3] == ["buildings", "roads", "water"]
    assert _union(lay2.layers["roads"]).area < road.area  # la route est mangée par l'eau
    assert _union(lay2.layers["water"]).area > water.area
    assert _union(lay2.layers["roads"]).intersection(_union(lay2.layers["water"])).area < 1e-6


def test_largeur_ligne_min_buse():
    data = make_data(SQUARE)
    s = make_settings()
    s.layers[1].width_mm = 0.1  # < buse -> relevé à la buse
    data.features["roads"] = [Feature(LineString([(100, 500), (900, 500)]), {})]
    lay = build_layers_2d(data, s)
    road = _union(lay.layers["roads"])
    assert math.isclose(road.bounds[3] - road.bounds[1], s.map.nozzle_mm, abs_tol=0.05)


def test_batiments_dilatation_hauteur_arrondie_plafond():
    data = make_data(SQUARE)
    s = make_settings(highlight={"osm_id": None})
    sc = s.map.max_size_mm / 1000
    data.features["buildings"] = [
        Feature(box(100, 100, 150, 150), {"osm_id": "way/1", "height_m": 7.3}),
        Feature(box(500, 500, 550, 550), {"osm_id": "way/2", "height_m": 500}),
        Feature(box(800, 800, 850, 850), {"osm_id": "way/3"}),
    ]
    lay = build_layers_2d(data, s)
    b = {f.props["osm_id"]: f for f in lay.layers["buildings"]}
    d = s.map.building_dilation_mm
    w = b["way/1"].geom.bounds[2] - b["way/1"].geom.bounds[0]
    assert math.isclose(w, 50 * sc + 2 * d, abs_tol=1e-6)
    for f in b.values():
        h = f.props["height_mm"]
        assert math.isclose(h / 0.2, round(h / 0.2), abs_tol=1e-6)
    assert b["way/1"].props["height_mm"] == round_to_layer(7.3 * 0.15)
    assert b["way/2"].props["height_mm"] == s.map.building_cap_mm
    assert b["way/3"].props["height_mm"] == round_to_layer(9 * 0.15)  # hauteur par défaut


def test_batiment_mis_en_avant():
    data = make_data(SQUARE)
    s = make_settings(highlight={"osm_id": "way/2", "filament": "13103", "extra_height_mm": 2.0})
    sc = s.map.max_size_mm / 1000
    data.features["buildings"] = [
        Feature(box(100, 100, 150, 150), {"osm_id": "way/1", "height_m": 20}),
        Feature(box(500, 500, 550, 550), {"osm_id": "way/2", "height_m": 5}),
    ]
    lay = build_layers_2d(data, s)
    assert [f.props["osm_id"] for f in lay.layers["buildings"]] == ["way/1"]
    (h,) = lay.layers["highlight"]
    assert list(lay.layers)[-1] == "highlight"
    # way/1 (20 m) est loin (70 mm) : la référence est le bâtiment lui-même
    assert math.isclose(h.props["height_mm"], round_to_layer(round_to_layer(5 * 0.15) + 2.0))
    assert h.props["highlight"] is True
    # un voisin plus haut à moins de 10 mm sert de référence
    data.features["buildings"].append(Feature(box(560, 500, 600, 550), {"osm_id": "way/3", "height_m": 20}))
    (h2,) = build_layers_2d(data, s).layers["highlight"]
    assert math.isclose(h2.props["height_mm"], round_to_layer(20 * 0.15 + 2.0))
    # même emprise que le bâtiment dilaté
    assert math.isclose(h.geom.area, (50 * sc + 2 * s.map.building_dilation_mm) ** 2, rel_tol=1e-6)


def test_batiment_mis_en_avant_introuvable():
    s = make_settings(highlight={"osm_id": "way/inconnu"})
    lay = build_layers_2d(make_data(), s)
    assert lay.warnings and "highlight" not in lay.layers


def test_filament_partage_reste_distinct_en_2d():
    s = make_settings()
    for ls in s.layers:
        ls.filament = "10102"
    lay = build_layers_2d(make_data(), s)
    assert {"water", "roads", "buildings"} <= set(lay.layers)


def test_couche_desactivee_absente():
    s = make_settings()
    s.layers[0].enabled = False
    assert "water" not in build_layers_2d(make_data(), s).layers


def test_layer_setting_sans_donnees():
    s = make_settings()
    s.layers.append(LayerSetting(id="rail", filament="10401", priority=0))
    assert build_layers_2d(make_data(), s).layers["rail"] == []


def test_ligne_largeur_buse_avec_virages_conservee():
    """Une ligne à la largeur de la buse, avec virages, n'est pas mangée par l'ouverture."""
    data = make_data(SQUARE)
    s = make_settings()
    s.layers[1].width_mm = s.map.nozzle_mm
    zigzag = LineString([(100, 500), (300, 600), (500, 450), (700, 620), (900, 500)])
    data.features["roads"] = [Feature(zigzag, {})]
    lay = build_layers_2d(data, s)
    road = _union(lay.layers["roads"])
    assert road.geom_type == "Polygon"  # un seul morceau, sans coupure
    scale = lay.scale
    assert road.area >= 0.95 * zigzag.length * scale * s.map.nozzle_mm


def test_priorites_index_spatial_equivaut_a_la_difference():
    """Le découpage par les zones occupées (index spatial) donne la même géométrie qu'une
    différence avec leur union."""
    from shapely.ops import unary_union

    from cartogen.geometry2d import _Occupied

    occ = _Occupied()
    pris = [box(0, 0, 2, 2), box(5, 5, 6, 6), box(1.5, 0, 3, 1)]
    occ.add(pris)
    g = unary_union([box(1, 1, 4, 4), box(10, 10, 11, 11)])
    attendu = g.difference(unary_union(pris))
    assert occ.cut(g).symmetric_difference(attendu).area < 1e-9


def test_batiment_mis_en_avant_minuscule_agrandi_et_conserve():
    data = make_data(SQUARE)  # 1000 m -> 200 mm : 0,2 mm/m
    s = make_settings(highlight={"osm_id": "way/2"})
    s.map.building_dilation_mm = 0.0
    data.features["buildings"] = [
        Feature(box(500, 500, 501, 501), {"osm_id": "way/2"}),  # 0,2 mm : sous la buse
        Feature(box(100, 100, 101, 101), {"osm_id": "way/3"}),
    ]
    lay = build_layers_2d(data, s)
    assert not lay.warnings
    (h,) = lay.layers["highlight"]
    x0, y0, x1, y1 = h.geom.bounds
    assert min(x1 - x0, y1 - y0) == pytest.approx(2.0, abs=1e-6)
    assert h.geom.centroid.distance(Point(0.1, 0.1)) < 1e-6
    # les autres bâtiments trop petits restent supprimés
    assert not lay.layers.get("buildings")
