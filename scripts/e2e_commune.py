"""Validation de bout en bout (réseau requis) : python scripts/e2e_commune.py [INSEE] [--relief]."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from cartogen import pipeline
from cartogen.schemas import Settings

insee = next((a for a in sys.argv[1:] if a.isdigit()), "93006")
t = time.time()
info = pipeline.commune_info(insee)
print(info.name, f"{info.width_m:.0f}x{info.height_m:.0f} m", len(info.layers), "couches", f"{time.time()-t:.1f}s")
s = Settings(insee=insee, commune_name=info.name)
s.map.relief = "--relief" in sys.argv
t = time.time()
r = pipeline.generate(s)
print(f"généré en {time.time()-t:.1f}s : {r.total_grams:.1f} g, {r.total_meters:.1f} m")
for f in r.files:
    print(f.file, f.filaments, "AMS dépassé" if f.over_ams_limit else "ok")
print("non manifold:", {k: v for k, v in r.non_manifold_edges.items() if v} or "aucune")
print("avertissements:", r.warnings)
print("sortie:", pipeline.output_dir() / r.job_id)
