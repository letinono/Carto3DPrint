import json
from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def boundary_json():
    return json.loads((FIX / "boundary.json").read_text(encoding="utf-8"))


@pytest.fixture
def data_json():
    return json.loads((FIX / "data.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def cache_isolé(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTOGEN_CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture(autouse=True)
def attentes_instantanees(monkeypatch):
    """Les réessais Overpass n'attendent pas réellement pendant les tests."""
    from cartogen import osm

    attentes: list[float] = []
    monkeypatch.setattr(osm, "_sleep", attentes.append)
    monkeypatch.delenv("CARTOGEN_OVERPASS_URLS", raising=False)
    return attentes
