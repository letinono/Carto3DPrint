# Contribuer à Cartogen

Merci de votre intérêt ! Les contributions passent par les issues et pull requests GitHub.

## Démarrage

1. Forkez le dépôt puis créez une branche : `git checkout -b feat/ma-fonctionnalite`.
2. Installez l'environnement : `start.bat` (Windows) ou, à la main :
   `pip install -e "backend[dev]"` puis `cd frontend && npm ci`.

## Avant une pull request

```
cd backend && ruff check . && pytest
cd frontend && npm run lint && npm run test -- --run && npm run build
```

- Les tests n'appellent jamais le réseau : utilisez `backend/tests/fixtures`.
- Aucune donnée personnelle, aucun chemin absolu dans le code ou les fichiers versionnés.
- Les contrats d'API sont dans `backend/cartogen/schemas.py` ; régénérez les types TS avec
  `python scripts/gen_types.py`.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/fr/v1.0.0/), atomiques, en français :
`feat(rose): placement automatique`, `fix(osm): repli sur le miroir Overpass`.

## Licence

En contribuant, vous acceptez que votre code soit publié sous licence MIT.
