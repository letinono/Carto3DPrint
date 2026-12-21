"""Contrôles de maillage."""
from __future__ import annotations

import numpy as np


def count_non_manifold_edges(vertices: np.ndarray, faces: np.ndarray) -> int:
    """Nombre d'arêtes non manifold : arêtes qui ne sont pas partagées par exactement
    deux triangles, ou dont les deux triangles ne sont pas orientés de façon opposée.

    Les sommets doivent être soudés (indices communs) ; 0 attendu pour un solide fermé.
    """
    f = np.asarray(faces, dtype=np.int64)
    if f.size == 0:
        return 0
    he = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])  # arêtes orientées
    # clé entière unique par arête non orientée (np.unique 1D, bien plus rapide qu'axis=0)
    n = int(f.max()) + 1
    key = np.minimum(he[:, 0], he[:, 1]) * n + np.maximum(he[:, 0], he[:, 1])
    _, inv, counts = np.unique(key, return_inverse=True, return_counts=True)
    bad = int((counts != 2).sum())
    # orientation : pour une arête partagée par 2 faces, les sens doivent être opposés
    forward = (he[:, 0] < he[:, 1]).astype(np.int64)
    sums = np.bincount(inv, weights=forward, minlength=len(counts))
    bad += int(((counts == 2) & (sums != 1)).sum())
    return bad
