# Attributions et licences tierces

## Données

| Source | Usage | Licence |
|---|---|---|
| © les contributeurs [OpenStreetMap](https://www.openstreetmap.org/copyright) | Bâtiments, routes, eau, végétation, limites communales (via Overpass) | ODbL 1.0 |
| IGN, RGE ALTI (service altimétrie de la Géoplateforme) | Relief | Licence Ouverte Etalab |
| Base Adresse Nationale (api-adresse.data.gouv.fr) et API Géo | Recherche de communes et d'adresses | Licence Ouverte Etalab 2.0 |

Les fichiers générés contenant des données OSM sont des « œuvres dérivées de base de données » :
conservez la mention « © les contributeurs OpenStreetMap, ODbL » lors de leur partage.

## Police

**Great Vibes** (Robert Leuschke), licence SIL Open Font License 1.1. Elle n'est pas versionnée :
`scripts/install_font.py` l'installe via `@fontsource/great-vibes` puis la convertit en TTF avec fonttools.

## Bibliothèques principales

Backend (Python) : FastAPI (MIT), Uvicorn (BSD-3), Pydantic (MIT), httpx (BSD-3),
Shapely (BSD-3), pyproj (MIT), manifold3d (Apache-2.0), trimesh (MIT), NumPy (BSD-3),
fonttools (MIT), Brotli (MIT), Matplotlib (licence PSF/BSD), mapbox-earcut (ISC),
pytest (MIT), Ruff (MIT).

Frontend (JavaScript) : React (MIT), Vite (MIT), TypeScript (Apache-2.0),
three.js (MIT), Vitest (MIT), ESLint (MIT), @fontsource/great-vibes (OFL-1.1).

Les versions exactes et licences complètes sont dans `backend/pyproject.toml` et
`frontend/package.json`.
