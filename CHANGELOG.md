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
