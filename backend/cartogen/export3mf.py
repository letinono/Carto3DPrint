"""Export 3MF au format Bambu Studio (un objet multi-pièces par fichier A/B/C)."""
from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Mapping
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from .filament_slots import assign_slots
from .schemas import Filament
from .types import PartMesh

BED_CENTER = (128.0, 128.0)  # plateau Bambu Lab A1 : 256 x 256 mm
ATTRIBUTION = "© les contributeurs OpenStreetMap, ODbL"
FILE_NAMES = {"A": "Cadre", "B": "Carte", "C": "Rose des vents"}

_NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
_NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_ILLEGAL_XML = re.compile("[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")

_FILAMENT_PROFILES = {
    "PLA": "Bambu PLA Basic @BBL A1",
    "PETG": "Bambu PETG Basic @BBL A1",
}


def _clean(text: str) -> str:
    """Retire les caractères interdits en XML 1.0 (le reste est échappé par le sérialiseur)."""
    return _ILLEGAL_XML.sub("", str(text))


def weld_mesh(vertices: np.ndarray, faces: np.ndarray, decimals: int | None = None):
    """Nettoie un maillage avant écriture.

    `decimals=None` (défaut) conserve les indices du maillage manifold3d, déjà soudé :
    fusionner par coordonnées créerait des arêtes non manifold aux sommets de pincement
    (deux solides qui se touchent en un point). Avec `decimals`, soude les soupes de
    triangles par arrondi. Dans les deux cas, retire les triangles dégénérés et les
    sommets inutilisés.
    """
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if decimals is None and len(v) and len(np.unique(v, axis=0)) < 0.8 * len(v):
        decimals = 5  # soupe de triangles (sommets non partagés) : soudure par arrondi
    if decimals is not None:
        v = np.round(v, decimals) + 0.0  # -0.0 -> 0.0
        uniq, inv = np.unique(v, axis=0, return_inverse=True)
        f = inv.ravel()[f]
        v = uniq
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])
    f = f[ok]
    used = np.unique(f)
    remap = np.full(len(v), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return v[used], remap[f]


def _mesh_xml(vertices: np.ndarray, faces: np.ndarray) -> str:
    vs = "\n".join(f'    <vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in vertices)
    ts = "\n".join(f'    <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces.tolist())
    return f"  <mesh>\n   <vertices>\n{vs}\n   </vertices>\n   <triangles>\n{ts}\n   </triangles>\n  </mesh>"


def _validated(xml: str) -> str:
    ET.fromstring(xml.encode("utf-8"))  # lève ParseError si mal formé
    return xml


def _model_xml(
    objects: list[tuple[int, str, np.ndarray, np.ndarray]],
    parent_id: int,
    parent_name: str,
    transform: str,
    metadata: Mapping[str, str],
) -> str:
    meta = {
        "Application": "Cartogen",
        "BambuStudio:3mfVersion": "1",
        "Title": parent_name,
        "Copyright": ATTRIBUTION,
        "LicenseTerms": "ODbL 1.0 - https://opendatacommons.org/licenses/odbl/",
        "Description": ATTRIBUTION,
        **{k: v for k, v in metadata.items() if k not in {"layer_height", "name"}},
    }
    out = ['<?xml version="1.0" encoding="UTF-8"?>']
    out.append(
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{_NS_CORE}" xmlns:p="{_NS_PROD}">'
    )
    for k, v in meta.items():
        out.append(f' <metadata name={quoteattr(_clean(k))}>{escape(_clean(v))}</metadata>')
    out.append(" <resources>")
    for oid, name, v, f in objects:
        out.append(f'  <object id="{oid}" name={quoteattr(_clean(name))} type="model">')
        out.append(_mesh_xml(v, f))
        out.append("  </object>")
    out.append(f'  <object id="{parent_id}" name={quoteattr(_clean(parent_name))} type="model">')
    out.append("   <components>")
    for oid, *_ in objects:
        out.append(f'    <component objectid="{oid}"/>')
    out.append("   </components>")
    out.append("  </object>")
    out.append(" </resources>")
    out.append(f' <build>\n  <item objectid="{parent_id}" transform="{transform}" printable="1"/>\n </build>')
    out.append("</model>")
    # Pas de re-parsing de validation ici : ce XML (plusieurs Mo) ne contient que des nombres
    # formatés et des textes échappés par quoteattr/escape.
    return "\n".join(out)


def _model_settings_xml(
    objects: list[tuple[int, str, int]], parent_id: int, parent_name: str, slot_main: int
) -> str:
    root = ET.Element("config")
    obj = ET.SubElement(root, "object", id=str(parent_id))
    ET.SubElement(obj, "metadata", key="name", value=_clean(parent_name))
    ET.SubElement(obj, "metadata", key="extruder", value=str(slot_main))
    for oid, name, slot in objects:
        part = ET.SubElement(obj, "part", id=str(oid), subtype="normal_part")
        ET.SubElement(part, "metadata", key="name", value=_clean(name))
        ET.SubElement(part, "metadata", key="matrix", value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1")
        ET.SubElement(part, "metadata", key="extruder", value=str(slot))
    plate = ET.SubElement(root, "plate")
    ET.SubElement(plate, "metadata", key="plater_id", value="1")
    ET.SubElement(plate, "metadata", key="plater_name", value="")
    ET.SubElement(plate, "metadata", key="locked", value="false")
    inst = ET.SubElement(plate, "model_instance")
    ET.SubElement(inst, "metadata", key="object_id", value=str(parent_id))
    ET.SubElement(inst, "metadata", key="instance_id", value="0")
    ET.indent(root)
    return _validated('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode"))


def _project_settings(slot_filaments: list[Filament], layer_height: float) -> str:
    n = len(slot_filaments)
    lh = f"{layer_height:g}"
    cfg = {
        "from": "project",
        "name": "project_settings",
        "version": "01.10.00.00",
        "printer_settings_id": "Bambu Lab A1 0.4 nozzle",
        "printer_model": "Bambu Lab A1",
        "printer_variant": "0.4",
        "print_settings_id": f"{lh}mm Standard @BBL A1",
        "nozzle_diameter": ["0.4"],
        "printable_area": ["0x0", "256x0", "256x256", "0x256"],
        "curr_bed_type": "Textured PEI Plate",
        "layer_height": lh,
        "initial_layer_print_height": lh,
        "filament_colour": [f.color.upper() for f in slot_filaments],
        "filament_type": [f.type for f in slot_filaments],
        "filament_settings_id": [_FILAMENT_PROFILES.get(f.type, _FILAMENT_PROFILES["PLA"])
                                 for f in slot_filaments],
        "filament_density": [f"{f.density:g}" for f in slot_filaments],
        "filament_diameter": ["1.75"] * n,
        "extruder_colour": ["#018001"],
        "different_settings_to_system": [""] * (n + 2),
    }
    return json.dumps(cfg, indent=4, ensure_ascii=False)


def _content_types() -> str:
    return _validated(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Types xmlns="{_NS_CT}">\n'
        ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        ' <Override PartName="/Metadata/model_settings.config" ContentType="text/xml"/>\n'
        ' <Override PartName="/Metadata/project_settings.config" ContentType="application/json"/>\n'
        "</Types>"
    )


def _rels() -> str:
    return _validated(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Relationships xmlns="{_NS_REL}">\n'
        ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        "</Relationships>"
    )


def write_3mf(
    file_id: str,
    parts: list[PartMesh],
    filaments: list[Filament],
    metadata: Mapping[str, str] | None = None,
) -> bytes:
    """3MF d'un fichier (A cadre, B carte, C rose) : un objet multi-pièces centré sur le
    plateau (128, 128), z min = 0, unités mm. Seules les pièces de `file_id` sont écrites."""
    metadata = dict(metadata or {})
    mine = [p for p in parts if p.file == file_id and len(p.faces) > 0]
    if not mine:
        raise ValueError(f"Aucune pièce pour le fichier {file_id}")
    by_code = {f.code: f for f in filaments}
    slots = assign_slots(mine)[file_id]
    slot_filaments = []
    for code in slots:
        if code not in by_code:
            raise ValueError(f"Filament inconnu « {code} »")
        slot_filaments.append(by_code[code])

    welded = [weld_mesh(p.vertices, p.faces) for p in mine]
    allv = np.concatenate([v for v, _ in welded])
    lo, hi = allv.min(axis=0), allv.max(axis=0)
    tx = BED_CENTER[0] - (lo[0] + hi[0]) / 2
    ty = BED_CENTER[1] - (lo[1] + hi[1]) / 2
    tz = -lo[2]
    transform = f"1 0 0 0 1 0 0 0 1 {tx:.6f} {ty:.6f} {tz:.6f}"

    parent_id = len(mine) + 1
    parent_name = metadata.get("name") or f"Cartogen {FILE_NAMES.get(file_id, file_id)}"
    objects = [(i + 1, p.name, v, f) for i, (p, (v, f)) in enumerate(zip(mine, welded, strict=True))]
    settings_objs = [(i + 1, p.name, slots[p.filament]) for i, p in enumerate(mine)]

    try:
        layer_height = float(metadata.get("layer_height", 0.2))
    except ValueError:
        layer_height = 0.2

    files = {
        "[Content_Types].xml": _content_types(),
        "_rels/.rels": _rels(),
        "3D/3dmodel.model": _model_xml(objects, parent_id, parent_name, transform, metadata),
        "Metadata/model_settings.config": _model_settings_xml(
            settings_objs, parent_id, parent_name, settings_objs[0][2]
        ),
        "Metadata/project_settings.config": _project_settings(slot_filaments, layer_height),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, content in files.items():
            z.writestr(name, content.encode("utf-8"))
    return buf.getvalue()
