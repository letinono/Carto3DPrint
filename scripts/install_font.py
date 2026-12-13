"""Installe la police Great Vibes (non versionnée) : woff @fontsource -> ttf (fontTools).

Usage : python scripts/install_font.py   (depuis la racine, après `npm install` du frontend)
"""
from __future__ import annotations

import sys
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
NAME = "great-vibes-latin-400-normal.woff"
CANDIDATES = [
    ROOT / "node_modules" / "@fontsource" / "great-vibes" / "files" / NAME,
    ROOT / "frontend" / "node_modules" / "@fontsource" / "great-vibes" / "files" / NAME,
]
DEST = ROOT / "backend" / "cartogen" / "fonts" / "GreatVibes-Regular.ttf"


def main() -> int:
    src = next((p for p in CANDIDATES if p.exists()), None)
    if src is None:
        print(f"Police introuvable : {NAME} (installer @fontsource/great-vibes)", file=sys.stderr)
        return 1
    font = TTFont(str(src))
    font.flavor = None  # woff -> sfnt
    DEST.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(DEST))
    print(f"Police écrite : {DEST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
