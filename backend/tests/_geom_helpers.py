"""Données synthétiques pour les tests de géométrie (aucun réseau)."""
from __future__ import annotations

from shapely.geometry import LineString, Polygon, box

from cartogen.schemas import HighlightSettings, LayerSetting, Settings
from cartogen.types import CommuneData, Feature

# Commune en pentagone irrégulier (L93, mètres) : le cadre a des coins libres.
BOUNDARY = Polygon([(0, 0), (1000, 0), (1100, 600), (500, 1000), (-50, 700)])
SQUARE = box(0, 0, 1000, 1000)


def make_data(boundary: Polygon = BOUNDARY) -> CommuneData:
    feats = {
        "buildings": [
            Feature(
                box(100 + i * 60, 100 + j * 60, 140 + i * 60, 140 + j * 60),
                {"osm_id": f"way/{i * 10 + j}", "height_m": 6 + i},
            )
            for i in range(6) for j in range(4)
        ],
        "roads": [
            Feature(LineString([(0, 300), (1000, 350)]), {}),
            Feature(LineString([(400, 0), (450, 900)]), {}),
        ],
        "water": [Feature(box(700, 300, 900, 500), {})],
    }
    return CommuneData("00000", "Test", boundary, feats, (2.0, 48.0))


def make_settings(**over) -> Settings:
    base: dict = {
        "insee": "00000",
        "commune_name": "Testville",
        "layers": [
            LayerSetting(id="water", filament="11603", mode="flush", priority=1),
            LayerSetting(id="roads", filament="13504", mode="raised", height_mm=0.4,
                         width_mm=1.2, priority=2),
            LayerSetting(id="buildings", filament="10102", priority=3),
        ],
        "highlight": HighlightSettings(osm_id="way/12"),
    }
    base.update(over)
    return Settings(**base)
