import httpx
import numpy as np
import pytest

from cartogen import elevation, geocode
from cartogen.errors import DataError
from cartogen.projection import to_l93, to_lonlat


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


COMMUNES = {"features": [
    {"geometry": {"coordinates": [2.35, 48.85]},
     "properties": {"citycode": "75056", "name": "Paris", "postcode": "75001",
                    "context": "75, Paris, Île-de-France"}},
    {"geometry": {"coordinates": [1.0, 2.0]}, "properties": {"name": "sans code"}},
]}


def test_search_communes():
    vus = []

    def h(req):
        vus.append(req.url.params)
        return httpx.Response(200, json=COMMUNES)

    r = geocode.search_communes("Paris", client=client_for(h))
    assert [c.insee for c in r] == ["75056"]
    assert r[0].name == "Paris" and r[0].lon == 2.35
    assert vus[0]["type"] == "municipality" and vus[0]["limit"] == "8"


def test_search_communes_erreur_propre():
    c = client_for(lambda req: httpx.Response(503))
    with pytest.raises(DataError):
        geocode.search_communes("Paris", client=c)
    assert geocode.search_communes("a") == []  # trop court, pas d'appel réseau


def test_search_address_filtre_insee():
    data = {"features": [
        {"geometry": {"coordinates": [2.0, 48.0]},
         "properties": {"label": "1 rue A 75001 Paris", "citycode": "75056"}},
        {"geometry": {"coordinates": [3.0, 49.0]},
         "properties": {"label": "1 rue A 93000 Autre", "citycode": "93001"}},
    ]}
    seen = []

    def h(req):
        seen.append(req.url.params)
        return httpx.Response(200, json=data)

    r = geocode.search_address("1 rue A", insee="75056", client=client_for(h))
    assert [a.insee for a in r] == ["75056"]
    assert seen[0]["citycode"] == "75056"
    # coordonnées Lambert 93 fournies pour situer l'adresse sur la carte
    x, y = to_l93([2.0, 48.0])
    assert (r[0].x_l93, r[0].y_l93) == pytest.approx((x, y))
    assert len(geocode.search_address("1 rue A", client=client_for(h))) == 2


def test_projection_aller_retour():
    p = np.array([[2.3522, 48.8566], [5.37, 43.30]])
    xy = to_l93(p)
    assert xy[0, 0] == pytest.approx(652000, abs=2000) and xy[0, 1] == pytest.approx(6862000, abs=2000)
    assert np.allclose(to_lonlat(xy), p, atol=1e-9)
    assert to_l93([2.35, 48.85]).shape == (2,)


def test_elevation_batching():
    pts = np.column_stack([np.linspace(2, 3, 6000), np.linspace(47, 48, 6000)])
    tailles = []

    def fetch(lons, lats):
        tailles.append(len(lons))
        return [float(i) for i in range(len(lons))]

    z = elevation.fetch_elevations(pts, fetch=fetch)
    assert tailles == [2500, 2500, 1000]
    assert z.shape == (6000,)
    # second appel : tout vient du cache
    elevation.fetch_elevations(pts, fetch=lambda *a: pytest.fail("cache non utilisé"))


def test_elevation_nodata_interpole():
    pts = np.array([[2.0, 47.0], [2.1, 47.0], [2.2, 47.0], [2.3, 47.0]])
    z = elevation.fetch_elevations(pts, fetch=lambda lo, la: [10.0, -99999, -99999, 40.0])
    assert z.tolist() == pytest.approx([10.0, 20.0, 30.0, 40.0])
    z2 = elevation.fetch_elevations(pts + 1, fetch=lambda lo, la: [-99999, 5.0, 6.0, -99999])
    assert z2.tolist() == [5.0, 5.0, 6.0, 6.0]


def test_elevation_tout_invalide_et_erreurs():
    pts = np.array([[2.0, 47.0], [2.1, 47.0]])
    with pytest.raises(DataError):
        elevation.fetch_elevations(pts, fetch=lambda lo, la: [-99999, -99999])
    with pytest.raises(DataError):
        elevation.fetch_elevations(pts + 5, fetch=lambda lo, la: [1.0])
    assert elevation.fetch_elevations(np.zeros((0, 2))).shape == (0,)
