# Architecture Cartogen

Contrats : `backend/cartogen/schemas.py` (source de vérité), types TS générés dans
`frontend/src/api/types.ts` (`python scripts/gen_types.py`).

## Modules backend (`backend/cartogen/`)

| Module | Responsable | Interface publique |
|---|---|---|
| `geocode.py` | Données | `search_communes(q)->list[CommuneSuggestion]`, `search_address(q, insee=None)->list[AddressHit]` |
| `osm.py` | Données | `load_commune(insee, force=False)->CommuneData` (cache disque `cache/osm/<insee>.json` ; miroirs `CARTOGEN_OVERPASS_URLS` ou mail.ru, overpass-api.de, private.coffee ; réessais avec attente, budget 8 min, rejet des `remark` d'erreur, repli sur l'ancien cache) ; `import_commune(insee, json)` (fichier issu de `query_import`) |
| `layers_osm.py` | Données | `LAYER_CATALOG: dict[str, LayerDef]`, `classify(raw)->dict[str, list[Feature]]` |
| `elevation.py` | Données | `fetch_elevations(lonlat: ndarray(n,2), batch=2500)->ndarray(n,)` (IGN `ign_rge_alti_wld`, cache) |
| `projection.py` | Données | `to_l93(lonlat)`, `to_lonlat(xy)` (pyproj EPSG:2154) |
| `geometry2d.py` | Géométrie | `build_layers_2d(data, settings)->Layers2D` : nettoyage, priorités, mm centrés |
| `relief.py` | Géométrie | `Terrain` : `height_at(xy)`, `ground_mesh` |
| `rose.py` | Géométrie | `rose_polygons(settings, name)`, `place_rose(...)->RosePlacement` |
| `solids.py` | Géométrie | `build_scene(data, settings)->Scene` (A cadre, B carte, C rose ; manifold3d) |
| `export3mf.py` | Export | `write_3mf(file_id, parts, filaments, metadata)->bytes` |
| `glb.py` / `preview_png.py` | Export | `scene_to_glb(scene)->bytes`, `render_png(scene)->bytes` |
| `quantities.py` | Export | `compute_quantities(scene, filaments)->list[PartQuantity]` |
| `pipeline.py`, `api.py` | Orchestrateur | endpoints FastAPI, jobs en mémoire + dossier `output/` |

## Types partagés (`backend/cartogen/types.py`)

```python
@dataclass class Feature:   geom: BaseGeometry  # L93 mètres
                            props: dict          # buildings: osm_id, height_m, name
@dataclass class CommuneData: insee:str; name:str; boundary:Polygon  # L93
                              features: dict[str, list[Feature]]; center_lonlat:(float,float)
@dataclass class Layers2D:  boundary: Polygon  # mm, centré (0,0), Y nord
                            scale: float       # mm par mètre
                            layers: dict[str, list[Feature]]  # mm, après nettoyage + priorités, ordre = priorité
@dataclass class PartMesh:  file:'A'|'B'|'C'; name:str; filament:str
                            vertices: ndarray(n,3) float64 mm; faces: ndarray(m,3) int
@dataclass class Scene:     parts: list[PartMesh]; warnings: list[str]
```

## Sémantique des modes de couche
Sol : z ∈ [0, T]. `flush` : poche de profondeur `depth_mm` remplie, dessus = T.
`recessed` : poche remplie, dessus = T − depth. `raised` : poche d'encastrement `depth_mm`
+ pièce dépassant de `height_mm`. Recouvrement 0,05 mm (latéral via poche érodée, et en Z).
PETG sur PLA : encastrement ≥ 0,6 mm.

## Règles transverses
- Aucun appel réseau dans les tests ; fixtures dans `backend/tests/fixtures`.
- Aucune donnée personnelle, aucun chemin absolu dans le code.
- Commits Conventional Commits, atomiques.
