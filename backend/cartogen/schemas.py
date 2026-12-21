"""Contrats d'API Cartogen (source de vérité).

Les types TypeScript du frontend sont générés depuis l'OpenAPI de ces modèles
(`python scripts/gen_types.py`). Ne pas modifier sans prévenir l'orchestrateur.

Conventions :
- Toutes les longueurs de `Settings` sont en millimètres imprimés, sauf mention « m ».
- Les coordonnées GeoJSON de l'aperçu 2D sont en mm, repère carte : origine au
  centre de la commune, X vers l'est, Y vers le NORD (le frontend inverse Y pour l'affichage).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- lieu


class CommuneSuggestion(BaseModel):
    insee: str
    name: str
    postcode: str | None = None
    context: str | None = None  # « 93 , Seine-Saint-Denis »
    lon: float
    lat: float


class AddressHit(BaseModel):
    label: str
    lon: float
    lat: float
    insee: str | None = None
    x_l93: float | None = None  # Lambert 93 (m), pour situer l'adresse exactement sur la carte
    y_l93: float | None = None


# ------------------------------------------------------------------- couches

LayerMode = Literal["flush", "recessed", "raised"]
"""flush   = affleurant : poche dans le sol remplie, dessus au niveau du sol.
recessed = en creux    : poche remplie, dessus `depth_mm` SOUS le sol.
raised   = en relief   : pièce posée sur le sol, dépasse de `height_mm`,
                         encastrée de `depth_mm` dans une poche."""

LayerGroup = Literal[
    "buildings", "roads", "rail", "water", "vegetation", "parking", "plazas", "boundaries"
]


class LayerInfo(BaseModel):
    """Couche détectée dans les données chargées + valeurs par défaut."""

    id: str
    label: str
    group: LayerGroup
    count: int
    default_color: str  # hex #RRGGBB (aperçu 2D uniquement)
    default_mode: LayerMode
    default_priority: int  # plus grand = passe devant
    default_width_mm: float | None = None  # routes / lignes seulement
    is_line: bool = False


class CommuneInfo(BaseModel):
    insee: str
    name: str
    center_lonlat: tuple[float, float]
    width_m: float  # emprise L93 de la commune
    height_m: float
    layers: list[LayerInfo]
    from_cache: bool
    warning: str | None = None  # ex. échec du rafraîchissement, ancien cache conservé
    attribution: str = "© les contributeurs OpenStreetMap, ODbL"


class BuildingHit(BaseModel):
    osm_id: str | None  # bâtiment OSM au point demandé, None si aucun assez proche
    distance_m: float | None = None  # 0 si le point est dans le bâtiment


class ImportQuery(BaseModel):
    """Requête Overpass à lancer soi-même pour importer une commune hors de l'appli."""

    insee: str
    query: str
    overpass_turbo_url: str
    download_urls: list[str]  # téléchargement direct du JSON, un lien par miroir


class LayerSetting(BaseModel):
    id: str
    enabled: bool = True
    filament: str  # code filament (table Filament)
    mode: LayerMode = "flush"
    depth_mm: float = 0.6  # encastrement (flush/recessed: profondeur de poche ; raised: encastrement)
    height_mm: float = 0.4  # relief seulement
    width_mm: float | None = None  # lignes (routes, cours d'eau, voies ferrées)
    priority: int = 0  # plus grand = passe devant


# ----------------------------------------------------------------- filaments


class Filament(BaseModel):
    code: str
    name: str
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")  # #RRGGBB
    type: Literal["PLA", "PETG"] = "PLA"
    density: float = Field(1.24, gt=0, le=5)  # g/cm3


DEFAULT_FILAMENTS: list[Filament] = [
    Filament(code="13103", name="Rouge", color="#C12E1F", type="PLA", density=1.24),
    Filament(code="10102", name="Blanc", color="#FFFFFF", type="PLA", density=1.24),
    Filament(code="30503", name="Vert", color="#3F8E43", type="PETG", density=1.27),
    Filament(code="11603", name="Bleu", color="#0A2989", type="PLA", density=1.24),
    Filament(code="13504", name="Gris", color="#9B9EA0", type="PLA", density=1.24),
    Filament(code="10401", name="Noir", color="#000000", type="PLA", density=1.24),
]


# ------------------------------------------------------------------ réglages


class HighlightSettings(BaseModel):
    osm_id: str | None = None  # ex. "way/123" ; None = aucun
    filament: str = "13103"
    extra_height_mm: float = 2.0  # au-dessus du bâtiment le plus haut
    address: str | None = None  # mémo UI


class MapSettings(BaseModel):
    relief: bool = False
    vertical_exaggeration: float = Field(1.5, ge=0, le=20)
    max_size_mm: float = Field(200.0, gt=10, le=256)
    ground_thickness_mm: float = Field(2.0, ge=0.4, le=20)
    ground_filament: str = "10102"
    nozzle_mm: float = Field(0.4, ge=0.2, le=1.0)
    layer_height_mm: float = Field(0.2, ge=0.05, le=0.4)
    # bâtiments
    building_scale_mm_per_m: float = Field(0.15, gt=0, le=2)
    building_cap_mm: float = Field(6.0, gt=0, le=50)
    building_dilation_mm: float = Field(0.4, ge=0, le=3)
    building_default_height_m: float = 9.0
    building_filament: str = "10102"


class FrameSettings(BaseModel):
    enabled: bool = True
    filament: str = "10401"
    margin_mm: float = Field(3.0, ge=0, le=30)
    base_thickness_mm: float = Field(0.8, ge=0.2, le=10)
    clearance_mm: float = Field(0.25, ge=0, le=2)
    border_height_mm: float = Field(1.5, ge=0, le=20)  # au-dessus du sol de la carte
    minimal_material: bool = False


class RoseSettings(BaseModel):
    enabled: bool = True
    text: str | None = Field(None, max_length=80)  # None -> nom de la commune
    font: str = "great-vibes"
    show_cardinals: bool = True
    size_mm: float = Field(30.0, gt=5, le=200)  # taille de la rose (diamètre)
    text_size_mm: float = Field(8.0, gt=1, le=100)
    filament: str = "10401"
    placement: Literal["auto", "manual"] = "auto"
    manual_xy_mm: tuple[float, float] | None = None  # centre, repère carte
    recess_mm: float = Field(0.4, gt=0, le=5)
    clearance_mm: float = Field(0.2, ge=0, le=2)


class Settings(BaseModel):
    """Préréglage complet = corps de /api/preview2d et /api/generate."""

    version: int = 1
    insee: str = Field(pattern=r"^[0-9AB]{5}$")
    commune_name: str = Field("", max_length=120)
    layers: list[LayerSetting] = Field(default_factory=list, max_length=100)
    filaments: list[Filament] = Field(default_factory=lambda: list(DEFAULT_FILAMENTS), max_length=40)
    highlight: HighlightSettings = Field(default_factory=HighlightSettings)
    map: MapSettings = Field(default_factory=MapSettings)
    frame: FrameSettings = Field(default_factory=FrameSettings)
    rose: RoseSettings = Field(default_factory=RoseSettings)


# ---------------------------------------------------------------- aperçu 2D


class GeoJSONFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: dict  # Polygon / MultiPolygon, coordonnées en mm (repère carte)
    properties: dict = Field(default_factory=dict)  # building: {"osm_id": "way/1", "height_m": 9}


class LayerGeoJSON(BaseModel):
    id: str
    features: list[GeoJSONFeature]


class Preview2D(BaseModel):
    boundary: dict  # GeoJSON géométrie (mm)
    scale_mm_per_m: float  # échelle carte (mm imprimés par mètre réel)
    size_mm: tuple[float, float]  # largeur, hauteur de la carte
    layers: list[LayerGeoJSON]  # dans l'ordre de dessin (priorité croissante)
    frame_outline: dict | None = None
    rose_box: dict | None = None  # polygone de la zone réservée (mm)
    rose_center: tuple[float, float] | None = None
    origin_l93: tuple[float, float] | None = None  # point L93 (m) placé en (0, 0) mm
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- génération

FileId = Literal["A", "B", "C"]  # A cadre, B carte, C rose


class PartQuantity(BaseModel):
    file: FileId
    part: str
    filament: str
    volume_mm3: float
    grams: float
    meters: float  # filament 1,75 mm


class PartInfo(BaseModel):
    file: FileId
    name: str  # nom stable, ex. "carte/sol", "cadre/bordure"
    filament: str
    color: str
    slot: int  # extrudeur 1..n, sans trou, propre au fichier
    glb_node: str  # nom du nœud dans le GLB


class FileSummary(BaseModel):
    file: FileId
    label: str
    filaments: list[str]  # codes dans l'ordre des slots
    n_filaments: int
    over_ams_limit: bool  # > 4 filaments


class GenerateResponse(BaseModel):
    job_id: str
    parts: list[PartInfo]
    files: list[FileSummary]
    quantities: list[PartQuantity]
    total_grams: float
    total_meters: float
    glb_url: str  # /api/jobs/{id}/scene.glb
    png_url: str
    files_urls: dict[str, str]  # "A" -> /api/jobs/{id}/A.3mf
    warnings: list[str] = Field(default_factory=list)
    non_manifold_edges: dict[str, int] = Field(default_factory=dict)  # part -> 0 attendu
    attribution: str = "© les contributeurs OpenStreetMap, ODbL"


class ApiError(BaseModel):
    detail: str
