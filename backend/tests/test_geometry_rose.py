import math

from shapely.geometry import box

from cartogen.geometry2d import build_layers_2d, ground_footprint
from cartogen.rose import (
    apply_rose_zone,
    find_font,
    frame_free_zone,
    place_rose,
    rose_clears_map,
    rose_footprint,
    rose_polygons,
    text_polygons,
)
from tests._geom_helpers import SQUARE, make_data, make_settings


def test_police_et_texte():
    assert find_font().exists()
    g = text_polygons("Lyon", 8.0)
    assert not g.is_empty and g.area > 0
    w1 = g.bounds[2] - g.bounds[0]
    w2 = text_polygons("Lyon", 16.0).bounds
    assert math.isclose(w2[2] - w2[0], 2 * w1, rel_tol=1e-6)


def test_rose_polygones():
    s = make_settings()
    r = rose_polygons(s, "Testville")
    assert not r.star.is_empty and not r.cardinals.is_empty and not r.text.is_empty
    minx, miny, maxx, maxy = r.all.bounds
    assert math.isclose(minx + maxx, 0, abs_tol=1e-6) and math.isclose(miny + maxy, 0, abs_tol=1e-6)
    s.rose.show_cardinals = False
    assert rose_polygons(s, "X").cardinals.is_empty
    s.rose.text = ""
    assert rose_polygons(s, "X").text.is_empty


def test_placement_auto_dans_le_cadre():
    s = make_settings()
    lay = build_layers_2d(make_data(), s)
    free = frame_free_zone(lay, s)
    assert free is not None
    p = place_rose(lay, s, "Testville")
    assert p.target == "frame"
    assert free.contains(p.box)
    assert not p.box.intersects(lay.boundary.buffer(s.frame.margin_mm))  # hors sol de la carte
    assert p.pocket.contains(p.shapes.all)


def test_placement_auto_dans_la_carte():
    s = make_settings()
    data = make_data(SQUARE)  # carré : aucun coin libre dans le cadre
    lay = build_layers_2d(data, s)
    p = place_rose(lay, s, "Testville")
    assert p.target == "map"
    assert lay.boundary.contains(p.box)
    # la zone choisie couvre peu de contenu : moins que la moyenne de candidates centrées
    from shapely.ops import unary_union
    content = unary_union([f.geom for fs in lay.layers.values() for f in fs])
    centre = box(-20, -15, 20, 15)
    assert p.box.intersection(content).area <= centre.intersection(content).area


def test_placement_map_si_cadre_minimal_ou_desactive():
    for kw in ({"minimal_material": True}, {"enabled": False}):
        s = make_settings()
        for k, v in kw.items():
            setattr(s.frame, k, v)
        lay = build_layers_2d(make_data(), s)
        assert frame_free_zone(lay, s) is None
        assert place_rose(lay, s, "T").target == "map"


def test_placement_manuel():
    s = make_settings()
    s.rose.placement = "manual"
    s.rose.manual_xy_mm = (10.0, -20.0)
    lay = build_layers_2d(make_data(), s)
    p = place_rose(lay, s, "Testville")
    assert p.center == (10.0, -20.0) and p.target == "map"
    bx = p.box.bounds
    assert math.isclose((bx[0] + bx[2]) / 2, 10.0, abs_tol=1e-6)
    assert math.isclose((bx[1] + bx[3]) / 2, -20.0, abs_tol=1e-6)


def test_zone_reservee_videe():
    s = make_settings()
    lay = build_layers_2d(make_data(SQUARE), s)
    p = place_rose(lay, s, "T")
    out = apply_rose_zone(lay, p.box)
    for fs in out.layers.values():
        for f in fs:
            assert f.geom.intersection(p.box).area < 1e-6


def test_placement_manuel_hors_carte_dans_le_cadre():
    s = make_settings()
    s.rose.placement = "manual"
    s.rose.manual_xy_mm = (0.0, -160.0)  # sous la carte (carré de 200 mm)
    lay = build_layers_2d(make_data(SQUARE), s)
    p = place_rose(lay, s, "T")
    assert p.target == "frame" and not p.warnings
    # à cheval sur le bord : toujours dans le cadre, la carte sera échancrée
    s.rose.manual_xy_mm = (0.0, -100.0)
    p = place_rose(lay, s, "T")
    assert p.target == "frame"
    foot = ground_footprint(lay, s)
    notched, w = rose_footprint(foot, p)
    assert not w and not notched.buffer(-1e-6).intersects(p.box)
    assert rose_clears_map(foot, p)
    # sans cadre : reste dans la carte, avec un avertissement
    s.frame.enabled = False
    p = place_rose(lay, s, "T")
    assert p.target == "map" and p.warnings
