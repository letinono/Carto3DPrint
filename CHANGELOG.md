# Journal des modifications

Format basé sur [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
le projet suit le [versionnage sémantique](https://semver.org/lang/fr/).

## [Non publié]

### Ajouté
- Version 0.1.0 (en préparation) : génération de cartes 3D de communes françaises
  (fichiers 3MF pour Bambu Lab A1 : cadre, carte, rose des vents).
- Données OpenStreetMap, altimétrie IGN (RGE ALTI), recherche Base Adresse Nationale.
- Interface web : recherche, couches, filaments, relief, cadre, rose, aperçu 2D/3D, export.
- Scripts de démarrage Windows (`start.bat`).
- Intégration continue GitHub Actions (lint, tests, build).
- Import d'un fichier JSON Overpass (`POST /api/import/{insee}`), avec liens de
  téléchargement direct et overpass-turbo (`GET /api/import/{insee}/query`).
- Miroirs Overpass configurables (`CARTOGEN_OVERPASS_URLS`).

### Modifié
- Génération environ 3 fois plus rapide sur les grandes communes (Bagnolet : ~51 s → ~15 s) et
  3MF de la carte 3 fois plus léger : arcs des lignes à 4 segments par quart de cercle,
  simplification des couches 2D à 0,02 mm, aperçu PNG calculé en tâche de fond, contrôle
  non manifold unique et plus rapide.

### Corrigé
- Rose placée manuellement : la zone peut être posée n'importe où ; hors de la carte, elle est
  logée dans le cadre, qui s'agrandit pour l'englober (la carte est échancrée si la zone la
  chevauche). La zone reste à l'endroit déposé dans l'aperçu 2D au lieu de revenir en arrière.
- Bâtiment mis en avant : affiché dans sa couleur et cliquable dans l'aperçu 2D (il apparaissait
  en gris) ; l'adresse recherchée est située via Lambert 93, comme la carte, et tombe sur le bon
  bâtiment.
- La zone de la rose se glisse directement dans l'aperçu 2D, même en placement automatique
  (elle passe alors en manuel), et le déplacement se termine même si la souris est relâchée hors
  de la carte.
- L'aperçu 3D signale quand les réglages ont changé depuis la génération (bouton « Régénérer »).
- Bâtiment mis en avant : sa hauteur se règle par rapport aux bâtiments voisins (moins de 1 cm
  sur la carte) et non plus au plus haut de la commune, qui en faisait une tour.
- `start.bat` reconstruit l'interface quand le code a changé (après `git pull`) ; avant, une
  ancienne interface restait servie.
- Les lignes à la largeur de la buse (chemins, voies de service) n'étaient plus coupées par
  morceaux dans les virages.
- Les réponses Overpass tronquées (délai ou mémoire dépassés, champ `remark`) ne sont
  plus acceptées ni mises en cache.
- Réessais Overpass avec attente croissante et `Retry-After`, sans réessai inutile sur
  403/400, et durée totale plafonnée à 8 minutes.
- Messages d'erreur Overpass lisibles, par miroir ; repli sur l'ancien cache (avec
  avertissement) quand un rechargement forcé échoue.
