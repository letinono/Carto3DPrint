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


def _status(code, headers=None):
    req = httpx.Request("POST", "https://x/api/interpreter")
    return httpx.HTTPStatusError("x", request=req, response=httpx.Response(code, headers=headers))


def _routeur(boundary_json, data_json, pannes, vus):
    """Poster factice : `pannes[hôte]` = liste d'exceptions/réponses à renvoyer d'abord."""
    def post(url, query):
        vus.append(url)
        for hote, file in pannes.items():
            if hote in url and file:
                r = file.pop(0)
                if isinstance(r, Exception):
                    raise r
                return r
        return boundary_json if "map_to_area" not in query else data_json
    return post


def test_reponse_tronquee_rejetee_et_non_cachee(boundary_json, data_json, tmp_path):
    tronque = {"elements": data_json["elements"][:1],
               "remark": "runtime error: Query timed out in \"query\" at line 3 after 240 seconds."}
    vus: list = []
    pannes = {"mail.ru": [tronque, tronque]}

    def post(url, query):
        if "map_to_area" in query and "mail.ru" in url:
            vus.append(url)
            return pannes["mail.ru"].pop(0)
        return boundary_json if "map_to_area" not in query else data_json

    d = osm.load_commune("99999", post=post)
    assert len(vus) == 2  # deux essais sur mail.ru, puis repli
    complet = osm.parse_overpass(boundary_json, data_json)
    assert sum(map(len, d.features.values())) == sum(map(len, complet.features.values()))
    cache = json.loads((tmp_path / "cache" / "osm" / "99999.json").read_text(encoding="utf-8"))
    assert "remark" not in cache["data"]


def test_tronque_partout_message_clair():
    def post(url, query):
        return {"elements": [], "remark": "runtime error: out of memory"}

    with pytest.raises(DataError, match="tronqué") as e:
        osm.fetch_overpass("q", post=post)
    assert "overpass-api.de" in str(e.value)
    assert "importez un fichier" in str(e.value)


def test_attente_croissante_et_retry_after(boundary_json, data_json, attentes_instantanees):
    vus: list = []
    pannes = {"mail.ru": [_status(504), _status(504)],
              "overpass-api.de": [_status(429, {"Retry-After": "7"})]}
    osm.fetch_overpass(osm.query_boundary("99999"), post=_routeur(boundary_json, data_json, pannes, vus))
    assert attentes_instantanees == [osm.ATTENTE_BASE_S, 7.0]
    assert [osm._hote(u) for u in vus] == ["maps.mail.ru", "maps.mail.ru",
                                           "overpass-api.de", "overpass-api.de"]


def test_pas_de_reessai_sur_403_ni_400(boundary_json, data_json, attentes_instantanees):
    vus: list = []
    pannes = {"mail.ru": [_status(403)], "overpass-api.de": [_status(400)]}
    osm.fetch_overpass("q", post=_routeur(boundary_json, data_json, pannes, vus))
    assert [osm._hote(u) for u in vus] == ["maps.mail.ru", "overpass-api.de",
                                           "overpass.private.coffee"]
    assert attentes_instantanees == []


def test_message_erreur_lisible_par_miroir():
    def post(url, query):
        if "mail.ru" in url:
            raise _status(504)
        if "overpass-api.de" in url:
            raise httpx.ReadTimeout("t")
        raise _status(403)

    with pytest.raises(DataError) as e:
        osm.fetch_overpass("q", post=post)
    msg = str(e.value)
    assert "maps.mail.ru : serveur saturé (504)" in msg
    assert "overpass-api.de : délai dépassé" in msg
    assert "accès refusé (403" in msg
    assert "HTTPStatusError" not in msg


def test_duree_maximale(monkeypatch):
    horloge = [0.0]
    monkeypatch.setattr(osm, "_now", lambda: horloge[0])

    def post(url, query):
        horloge[0] += 200  # chaque essai consomme 200 s
        raise httpx.ReadTimeout("t")

    appels = []
    with pytest.raises(DataError, match="Durée maximale"):
        osm.fetch_overpass("q", post=lambda u, q: (appels.append(u), post(u, q))[1])
    assert len(appels) == 3  # 600 s > 480 s : on s'arrête sans parcourir les 6 essais


def test_miroirs_configurables(monkeypatch, boundary_json, data_json):
    monkeypatch.setenv("CARTOGEN_OVERPASS_URLS", " https://a.test/api/interpreter ,https://b.test/i")
    assert osm.overpass_urls() == ["https://a.test/api/interpreter", "https://b.test/i"]
    vus: list = []
    osm.load_commune("99999", post=_routeur(boundary_json, data_json, {}, vus))
    assert set(vus) == {"https://a.test/api/interpreter"}


def test_repli_sur_ancien_cache(boundary_json, data_json):
    osm.load_commune("99999", post=faux_post(boundary_json, data_json, []))

    def panne(url, query):
        raise httpx.ConnectError("x")

    d = osm.load_commune("99999", force=True, post=panne)
    assert d.from_cache and d.warning and "ancienne version" in d.warning


def test_sans_cache_l_erreur_remonte():
    def panne(url, query):
        raise httpx.ConnectError("x")

    with pytest.raises(DataError, match="injoignable"):
        osm.load_commune("99999", force=True, post=panne)


# ------------------------------------------------------------ import de fichier


def _fichier_import(boundary_json, data_json):
    return {"version": 0.6, "elements": boundary_json["elements"] + data_json["elements"]}


def test_import_fichier(boundary_json, data_json, tmp_path):
    d = osm.import_commune("99999", _fichier_import(boundary_json, data_json))
    ref = osm.parse_overpass(boundary_json, data_json, "99999")
    assert d.name == ref.name and d.boundary.equals(ref.boundary)
    assert {k: len(v) for k, v in d.features.items()} == {k: len(v) for k, v in ref.features.items()}
    cache = json.loads((tmp_path / "cache" / "osm" / "99999.json").read_text(encoding="utf-8"))
    assert cache["source"] == "import"
    assert osm.load_commune("99999", post=lambda u, q: pytest.fail("réseau")).from_cache


def test_import_mauvaise_commune(boundary_json, data_json):
    with pytest.raises(DataError, match="INSEE 12345"):
        osm.import_commune("12345", _fichier_import(boundary_json, data_json))


def test_import_fichier_invalide_ou_tronque(boundary_json, data_json):
    with pytest.raises(DataError, match="non utilisable"):
        osm.import_commune("99999", {"type": "FeatureCollection", "features": []})
    tronque = _fichier_import(boundary_json, data_json) | {"remark": "runtime error: Query timed out"}
    with pytest.raises(DataError, match="tronqué"):
        osm.import_commune("99999", tronque)


def test_requete_import_et_liens():
    q = osm.query_import("99999")
    assert '"ref:INSEE"="99999"' in q and ".c out geom;" in q and "map_to_area" in q
    turbo, liens = osm.import_links("99999")
    assert turbo.startswith(osm.OVERPASS_TURBO + "?Q=")
    assert len(liens) == len(osm.OVERPASS_URLS) and all("?data=" in u for u in liens)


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
