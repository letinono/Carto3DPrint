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
