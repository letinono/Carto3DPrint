"""Génère frontend/src/api/types.ts depuis le schéma OpenAPI de l'API.

Usage : python scripts/gen_types.py   (nécessite `npm install` dans frontend/)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from cartogen.api import app  # noqa: E402

out = ROOT / "frontend" / "src" / "api"
out.mkdir(parents=True, exist_ok=True)
spec = out / "openapi.json"
spec.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False), encoding="utf-8")
subprocess.run(
    ["npx", "openapi-typescript", str(spec), "-o", str(out / "types.ts")],
    cwd=ROOT / "frontend", check=True, shell=(sys.platform == "win32"),
)
print("types.ts généré")
