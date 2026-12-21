# Journal des modifications

Format basé sur [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
le projet suit le [versionnage sémantique](https://semver.org/lang/fr/).

## [Non publié]

### Modifié
- Aperçu 2D et génération plus rapides sur les grandes communes (Saint-Yrieix-la-Perche :
  aperçu 22 s → 10 s, puis ~2 s quand seuls la rose, le cadre ou les filaments changent ;
  génération après l'aperçu 27 s → 7 s). Les couches 2D sont gardées en cache entre l'aperçu
  et la génération, le découpage par priorité passe par un index spatial, le placement
  automatique de la rose et le nettoyage des couches sont accélérés.

### Corrigé
- Bâtiment mis en avant : agrandi à au moins 2 mm de large et jamais supprimé comme trop
  petit, pour rester visible sur une grande commune (une maison y fait 0,15 mm).
- Sélection d'un bâtiment : plus de repli silencieux sur l'ancien calcul (faux de plusieurs
  centaines de mètres) quand le serveur n'est pas à jour ; un message demande de relancer
  `start.bat`.
- Bâtiment mis en avant : l'adresse et le clic choisissent le bâtiment d'après ses contours
  OSM réels (nouvelle route `/api/building_at`). En centre-ville d'une grande commune, les
  emprises élargies pour l'impression des maisons mitoyennes se recouvrent et l'adresse tombait
  sur une voisine. Un point d'adresse dans la rue prend le bâtiment le plus proche (30 m).

## [0.1.0] - 2026-12-21

Première version publique : génération de cartes 3D multicolores de communes
françaises, prêtes à imprimer sur Bambu Lab A1 avec AMS lite (4 filaments).

### Ajouté
- Génération de trois fichiers 3MF au format Bambu Studio : A (cadre),
  B (carte), C (rose des vents et nom de la commune), avec attribution des
  emplacements de filament et calcul des quantités (volume, grammes, mètres).
- Données OpenStreetMap via Overpass (frontière exacte de la commune, catalogue
  des couches, cache disque, miroirs avec nouvel essai), projection Lambert 93.
- Relief à partir de l'altimétrie IGN RGE ALTI (requêtes par lots, cache,
  exagération réglable) ou terrain plat.
- Recherche de commune via la Base Adresse Nationale.
- Rose des vents et nom de la commune en polygones, placement automatique ou
  manuel.
- Bâtiment mis en avant : une adresse peut être choisie pour colorer et surélever son
  bâtiment avec un filament dédié.
- Export GLB de l'assemblage et aperçu PNG.
- Import d'un fichier JSON Overpass (`POST /api/import/{insee}`), avec liens de
  téléchargement direct et overpass-turbo (`GET /api/import/{insee}/query`),
  pour les cas où aucun serveur Overpass ne répond.
- Miroirs Overpass configurables (`CARTOGEN_OVERPASS_URLS`).
- Contrôle des arêtes non manifold sur les solides générés.
- API FastAPI (pipeline de génération, suivi des tâches) avec types TypeScript
  générés depuis les schémas.
- Interface web (Vite, React, TypeScript) : recherche, couches, filaments,
  relief, cadre, rose, aperçu 2D Leaflet et aperçu 3D, export.
- Serveur d'API factice pour le développement du frontend.
- Script de démarrage Windows (`start.bat`).
- Intégration continue GitHub Actions (lint, tests, build), licence MIT,
  guide de contribution et modèles GitHub.

### Modifié
- Génération environ 3 fois plus rapide sur les grandes communes (Bagnolet :
  ~51 s → ~15 s) et 3MF de la carte 3 fois plus léger : arcs des lignes à
  4 segments par quart de cercle, simplification des couches 2D à 0,02 mm,
  aperçu PNG calculé en tâche de fond, contrôle non manifold unique et plus
  rapide.

### Corrigé
- Validation des entrées de l'API et purge des anciennes tâches.
- Soudure des pièces 3MF sans pincement ; séparation des polygones tangents.
- Altimétrie IGN interrogée en POST JSON avec nouvel essai.
- Attribution IGN ajoutée aux mentions.
- Aperçu 2D rendu en canvas, masquage des pièces 3D par nom de nœud,
  filaments par défaut par groupe.
- Rose placée manuellement : la zone peut être posée n'importe où ; hors de la
  carte, elle est logée dans le cadre, qui s'agrandit pour l'englober (la carte
  est échancrée si la zone la chevauche). La zone reste à l'endroit déposé dans
  l'aperçu 2D au lieu de revenir en arrière.
- Bâtiment mis en avant : affiché dans sa couleur et cliquable dans l'aperçu 2D
  (il apparaissait en gris) ; l'adresse recherchée est située via Lambert 93,
  comme la carte, et tombe sur le bon bâtiment.
- La zone de la rose se glisse directement dans l'aperçu 2D, même en placement
  automatique (elle passe alors en manuel), et le déplacement se termine même si
  la souris est relâchée hors de la carte.
- L'aperçu 3D signale quand les réglages ont changé depuis la génération
  (bouton « Régénérer »).
- Bâtiment mis en avant : sa hauteur se règle par rapport aux bâtiments voisins
  (moins de 1 cm sur la carte) et non plus au plus haut de la commune, qui en
  faisait une tour.
- `start.bat` reconstruit l'interface quand le code a changé (après `git pull`) ;
  avant, une ancienne interface restait servie.
- Les lignes à la largeur de la buse (chemins, voies de service) ne sont plus
  coupées par morceaux dans les virages.
- Les réponses Overpass tronquées (délai ou mémoire dépassés, champ `remark`) ne
  sont plus acceptées ni mises en cache.
- Réessais Overpass avec attente croissante et `Retry-After`, sans réessai
  inutile sur 403/400, et durée totale plafonnée à 8 minutes.
- Messages d'erreur Overpass lisibles, par miroir ; repli sur l'ancien cache
  (avec avertissement) quand un rechargement forcé échoue.

### Limites connues
- Les 3MF sont validés par des tests automatiques mais n'ont pas encore été
  ouverts dans toutes les versions de Bambu Studio.
- Connexion Internet requise au premier chargement (Overpass, IGN), sauf import
  d'un fichier JSON Overpass.
- Relief non vérifié avec les dernières optimisations de performance.
- `start.bat` est réservé à Windows (le backend reste portable).

[Non publié]: https://github.com/letinono/Carto3DPrint/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/letinono/Carto3DPrint/releases/tag/v0.1.0
