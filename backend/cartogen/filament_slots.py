"""Attribution des emplacements (extrudeurs) de filament, propre à chaque fichier A/B/C."""
from __future__ import annotations

from collections.abc import Iterable

from .schemas import FileSummary
from .types import PartMesh

AMS_LIMIT = 4  # AMS lite : 4 emplacements
FILE_LABELS: dict[str, str] = {"A": "Cadre", "B": "Carte", "C": "Rose des vents"}


def _is_printable(part: PartMesh) -> bool:
    return len(part.faces) > 0 and len(part.vertices) > 0


def used_filaments(parts: Iterable[PartMesh], file_id: str) -> list[str]:
    """Codes de filament réellement utilisés par le fichier, dans l'ordre de première apparition."""
    seen: list[str] = []
    for p in parts:
        if p.file == file_id and _is_printable(p) and p.filament not in seen:
            seen.append(p.filament)
    return seen


def assign_slots(parts: Iterable[PartMesh]) -> dict[str, dict[str, int]]:
    """Pour chaque fichier : code filament -> emplacement 1..n, sans trou."""
    parts = list(parts)
    out: dict[str, dict[str, int]] = {}
    for file_id in sorted({p.file for p in parts}):
        codes = used_filaments(parts, file_id)
        if codes:
            out[file_id] = {c: i + 1 for i, c in enumerate(codes)}
    return out


def part_slot(slots: dict[str, dict[str, int]], part: PartMesh) -> int:
    """Emplacement (extrudeur) d'une pièce."""
    return slots[part.file][part.filament]


def summarize_files(parts: Iterable[PartMesh]) -> list[FileSummary]:
    """Résumé par fichier ; `over_ams_limit` si plus de 4 filaments."""
    slots = assign_slots(parts)
    res = []
    for file_id, mapping in slots.items():
        n = len(mapping)
        res.append(
            FileSummary(
                file=file_id,  # type: ignore[arg-type]
                label=FILE_LABELS.get(file_id, file_id),
                filaments=list(mapping),
                n_filaments=n,
                over_ams_limit=n > AMS_LIMIT,
            )
        )
    return res
