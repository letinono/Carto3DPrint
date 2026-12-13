# Cartogen

Génère des **cartes 3D de communes françaises** à imprimer en multicolore sur une
**Bambu Lab A1** (AMS lite, 4 filaments) : un cadre, une carte (sol, bâtiments, routes, eau,
végétation…) et une rose des vents avec le nom de la commune. Données OpenStreetMap et IGN,
exports 3MF prêts pour Bambu Studio. Licence MIT.

## Captures d'écran

| | |
|---|---|
| ![Recherche d'une commune et choix des couches](docs/screenshots/01-commune-couches.png) | ![Aperçu 2D avec bâtiment mis en valeur](docs/screenshots/02-apercu-2d.png) |
| ![Aperçu 3D de la carte, du cadre et de la rose](docs/screenshots/03-apercu-3d.png) | ![Quantités de filament et export des fichiers 3MF](docs/screenshots/04-export.png) |

Les images sont à placer dans `docs/screenshots/` (PNG, versionnés).

## Installation (Windows)

Prérequis : [Python 3.11+](https://www.python.org/downloads/) (cocher « Add to PATH »),
[Node.js 20+](https://nodejs.org/), [git](https://git-scm.com/).

```
git clone https://github.com/letinono/Carto3DPrint.git
cd Carto3DPrint
start.bat
```

`start.bat` est idempotent. Il :
1. vérifie Python et Node ;
2. crée `.venv` et installe le backend (`pip install -e backend[dev]`) ;
3. lance `npm install` dans `frontend/` ;
4. télécharge puis convertit la police Great Vibes (`scripts/install_font.py`) ;
5. construit `frontend/dist` s'il est absent ;
6. ouvre `http://127.0.0.1:8000` et lance `uvicorn cartogen.api:app` (le port se règle avec
   `CARTOGEN_PORT`, voir `.env.example` : ce sont de simples variables d'environnement).

Développement : `cd frontend && npm run dev` (Vite) en parallèle du serveur FastAPI.

## Utilisation

L'interface comporte 8 sections, de haut en bas :

1. **Commune** : saisissez un nom ; choisissez la suggestion. Les données OSM sont chargées puis mises en cache.
2. **Couches** : activez les couches détectées, choisissez filament, mode (affleurant, en creux, en relief), profondeur, hauteur, largeur des lignes et priorité.
3. **Filaments** : table des filaments (code, couleur, PLA/PETG, densité).
4. **Carte** : taille maximale, épaisseur du sol, relief et exagération verticale, buse, hauteur de couche, échelle et dilatation des bâtiments.
5. **Mise en valeur** : sélectionnez un bâtiment (par adresse, ex. « Place de la Mairie » de votre commune, ou en cliquant sur l'aperçu) pour le surélever dans une couleur dédiée.
6. **Cadre** : marge, épaisseur, jeu, hauteur de bordure, mode matière minimale.
7. **Rose des vents** : texte, taille, cardinaux, placement automatique ou manuel.
8. **Génération et export** : aperçu 3D, quantités (g, m) par pièce, alertes, téléchargement des fichiers A (cadre), B (carte) et C (rose) en 3MF, aperçu PNG.

Les réglages peuvent être sauvegardés sous forme de préréglage.

## Paramètres principaux

Voir `backend/cartogen/schemas.py` (source de vérité). Toutes les longueurs sont en mm imprimés.
Mode d'une couche : `flush` (affleurant), `recessed` (en creux, dessus sous le sol de la profondeur
choisie), `raised` (en relief, encastré). Recouvrement de 0,05 mm entre pièces. Pour du PETG sur PLA,
un encastrement d'au moins 0,6 mm est recommandé.

## Import dans Bambu Studio / A1

1. Ouvrez chaque fichier `.3mf` (A, B, C) dans Bambu Studio : les pièces sont déjà assignées aux extrudeurs.
2. Associez chaque extrudeur à votre filament dans l'AMS lite (4 emplacements maximum par fichier ; l'interface signale un dépassement).
3. Hauteur de couche 0,2 mm, buse 0,4 mm ; vérifiez l'aperçu des tranches puis imprimez.

## Limites connues

- Maximum de 4 filaments par fichier (AMS lite).
- Dépend d'Overpass et du service IGN : une connexion Internet est requise au premier chargement (cache ensuite).
- Très grandes communes : calcul long et fichiers lourds.
- Le relief est une approximation lissée ; les bâtiments sont extrudés sans toitures détaillées.
- Windows uniquement pour `start.bat` (le backend reste portable).

## Tests et contribution

Voir [CONTRIBUTING.md](CONTRIBUTING.md) et [CHANGELOG.md](CHANGELOG.md).

## Attributions

- © les contributeurs [OpenStreetMap](https://www.openstreetmap.org/copyright), licence ODbL.
- IGN, altimétrie RGE ALTI.
- Base Adresse Nationale, Licence Ouverte.
- Police Great Vibes, licence SIL OFL, non versionnée : installée via `@fontsource/great-vibes` puis convertie en TTF avec fonttools.

Détails : [NOTICE/ATTRIBUTIONS.md](NOTICE/ATTRIBUTIONS.md). Code sous [licence MIT](LICENSE).
