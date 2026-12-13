"""Erreurs propres du module Données (message lisible, sans trace réseau brute)."""
from __future__ import annotations


class DataError(RuntimeError):
    """Échec d'accès aux données externes (géocodage, Overpass, altimétrie) ou données invalides."""
