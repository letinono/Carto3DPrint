import numpy as np
from shapely.geometry import box

from cartogen.relief import Terrain


def test_plat():
    t = Terrain.flat(2.0)
    assert t.is_flat
    assert np.allclose(t.height_at(np.array([[0, 0], [5, 5]])), 2.0)
    xs, ys, z = t.sample_grid((0, 0, 10, 10))
    assert z.shape == (len(ys), len(xs)) and np.allclose(z, 2.0)


def test_altitude_min_ramenee_au_sol_et_exageration():
    # pente de 0 à 100 m d'altitude le long de x, grille L93
    xs = np.array([0.0, 1000.0])
    ys = np.array([0.0, 1000.0])
    z = np.array([[100.0, 200.0], [100.0, 200.0]])
    t = Terrain.from_grid(xs, ys, z, ground_thickness_mm=2.0, vertical_exaggeration=2.0)
    t.bind(scale=0.1, origin=(500.0, 500.0))  # 0,1 mm/m ; carte (0,0) = L93 (500, 500)
    t.fit(box(-50, -50, 50, 50))
    assert np.isclose(t.height_at(np.array([-50.0, 0.0]))[0], 2.0)
    # +100 m d'altitude -> 100 * 0,1 * 2 = 20 mm
    assert np.isclose(t.height_at(np.array([50.0, 0.0]))[0], 22.0)
    assert np.isclose(t.max_height_mm, 22.0)
    assert t.height_at(np.array([[0.0, 0.0], [10.0, 0.0]])).shape == (2,)


def test_grille_echantillonnage_adaptee():
    t = Terrain(2.0, lambda xy: xy[:, 0] * 0.0, scale=1.0)
    xs, ys, z = t.sample_grid((0, 0, 1000, 500), max_cells=100)
    assert len(xs) <= 102 and z.shape == (len(ys), len(xs))
