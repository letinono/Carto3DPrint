import json

import httpx
import pytest
from shapely.geometry import LineString, Polygon

from cartogen import osm
from cartogen.errors import DataError
from cartogen.layers_osm import LAYER_CATALOG, building_height, classify, is_underground


@pytest.fixture
def commune(boundary_json, data_json):
    return osm.parse_overpass(boundary_json, data_json)


def ids(commune, layer):
    return {f.props["osm_id"] for f in commune.features.get(layer, [])}


def test_frontiere_assemblee_depuis_trois_ways(commune):
    b = commune.boundary
    assert isinstance(b, Polygon) and b.is_valid
    assert 7e5 < b.area < 9e5  # ~1000 x 800 m
    assert commune.name == "Exemple-sur-Test"
    assert commune.insee == "99999"
    lon, lat = commune.center_lonlat
    assert 1 < lon < 5 and 45 < lat < 49


def test_catalogue_complet():
    attendu = {
        "buildings", "roads_motorway", "roads_trunk", "roads_primary", "roads_secondary",
        "roads_tertiary", "roads_residential", "roads_service", "roads_pedestrian",
        "roads_path", "railway", "water_area", "water_line", "veg_parks", "veg_forest",
        "veg_grass", "veg_sports", "veg_cemetery", "veg_allotments", "veg_orchard",
        "parking", "plaza", "neighbourhoods",
    }
    assert set(LAYER_CATALOG) == attendu
    for d in LAYER_CATALOG.values():
        assert d.color.startswith("#") and len(d.color) == 7
        if d.is_line:
            assert d.width_mm is not None and d.width_mm >= 0.4
        else:
            assert d.width_mm is None


def test_batiments_et_hauteurs(commune):
    par_id = {f.props["osm_id"]: f for f in commune.features["buildings"]}
    assert par_id["way/101"].props["height_m"] == 9.0  # défaut
    assert par_id["way/102"].props["height_m"] == 12.5  # height="12.5 m"
    assert par_id["way/103"].props["height_m"] == 16.0  # 5 niveaux * 3 + 1
    assert par_id["way/104"].props["height_m"] == 6.0  # building:height
    assert par_id["way/104"].props["name"] == "Mairie"
    assert isinstance(par_id["way/101"].geom, Polygon)


def test_multipolygone_avec_trou(commune):
    f = next(f for f in commune.features["buildings"] if f.props["osm_id"] == "relation/105")
    assert len(f.geom.interiors) == 1
    assert f.geom.area == pytest.approx(40 * 40 - 10 * 10, rel=0.02)


def test_hauteur_unites():
    assert building_height({"height": "8,5"}) == 8.5
    assert building_height({"building:levels": "2"}) == 7.0
    assert building_height({"height": "abc"}) == 9.0


def test_routes_par_categorie(commune):
    assert ids(commune, "roads_primary") == {"way/201"}
    assert ids(commune, "roads_tertiary") == {"way/202"}
    assert ids(commune, "roads_service") == {"way/204"}
    assert ids(commune, "roads_path") == {"way/205", "way/210"}
    assert ids(commune, "roads_motorway") == {"way/209"}
    for f in commune.features["roads_primary"]:
        assert isinstance(f.geom, LineString)


def test_exclusion_tunnels_et_souterrain(commune):
    tous = set().union(*(ids(commune, k) for k in commune.features))
    assert "way/206" not in tous  # tunnel=yes
    assert "way/207" not in tous  # layer=-1
    assert "way/302" not in tous  # voie ferrée en tunnel
    assert "way/208" in tous  # pont layer=1 conservé
    assert is_underground({"location": "underground"})
    assert is_underground({"tunnel": "culvert"})
    assert not is_underground({"tunnel": "no", "layer": "0"})


def test_autres_couches(commune):
    assert ids(commune, "railway") == {"way/301"}
    assert ids(commune, "water_area") == {"way/401"}
    assert ids(commune, "water_line") == {"way/402"}
    assert ids(commune, "veg_parks") == {"way/501"}
    assert ids(commune, "veg_forest") == {"way/502"}
    assert ids(commune, "parking") == {"way/601"}
    assert ids(commune, "plaza") == {"way/602"}
    assert ids(commune, "neighbourhoods") == {"way/701"}


def test_coordonnees_en_l93(commune):
    x, y = commune.features["buildings"][0].geom.centroid.coords[0]
    assert 6e5 < x < 8e5 and 6.5e6 < y < 6.7e6


def test_classify_ignore_noeuds_et_sans_tags():
    assert classify([{"type": "node", "id": 1, "lat": 47, "lon": 3, "tags": {"place": "suburb"}}]) == {}


# ------------------------------------------------------------ HTTP / cache


def faux_post(boundary_json, data_json, appels):
    def post(url, query):
        appels.append((url, query))
        return boundary_json if "map_to_area" not in query else data_json
    return post


def test_load_commune_cache(boundary_json, data_json, tmp_path):
    appels: list = []
    post = faux_post(boundary_json, data_json, appels)
    a = osm.load_commune("99999", post=post)
    assert not a.from_cache and len(appels) == 2
    assert (tmp_path / "cache" / "osm" / "99999.json").exists()
    b = osm.load_commune("99999", post=post)
    assert b.from_cache and len(appels) == 2
    c = osm.load_commune("99999", force=True, post=post)
    assert not c.from_cache and len(appels) == 4


def test_cache_corrompu_retelecharge(boundary_json, data_json, tmp_path):
    p = tmp_path / "cache" / "osm"
    p.mkdir(parents=True)
    (p / "99999.json").write_text("{pas du json", encoding="utf-8")
    d = osm.load_commune("99999", post=faux_post(boundary_json, data_json, []))
    assert not d.from_cache
    json.loads((p / "99999.json").read_text(encoding="utf-8"))


def test_repli_miroir(boundary_json, data_json):
    vus = []

    def post(url, query):
        vus.append(url)
        if "mail.ru" in url:
            raise httpx.ConnectError("hors ligne")
        return boundary_json if "map_to_area" not in query else data_json

    osm.load_commune("99999", post=post)
    assert vus[0] == osm.OVERPASS_URLS[0]
    assert osm.OVERPASS_URLS[1] in vus


def test_tous_miroirs_en_panne():
    def post(url, query):
        raise httpx.ConnectError("x")

    with pytest.raises(DataError):
        osm.load_commune("99999", post=post)


def test_requetes_contiennent_insee_et_map_to_area():
    assert '"ref:INSEE"="99999"' in osm.query_boundary("99999")
    assert "map_to_area" in osm.query_data("99999")
    assert "out geom" in osm.query_data("99999")


def test_insee_invalide():
    with pytest.raises(DataError):
        osm.load_commune("../x")


def test_frontiere_absente():
    with pytest.raises(DataError):
        osm.parse_overpass({"elements": []}, {"elements": []})
