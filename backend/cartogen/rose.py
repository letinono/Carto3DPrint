"""Rose des vents et nom de la commune : texte -> polygones (fontTools), placement, zone réservée."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import shapely
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from shapely.affinity import scale as affine_scale
from shapely.affinity import translate
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from .geometry2d import ground_footprint, polygons_of
from .schemas import Settings
from .types import Feature, Layers2D

FONT_DIR = Path(__file__).parent / "fonts"
FONT_NAME = "GreatVibes-Regular.ttf"
PAD_MM = 0.6  # marge de la zone réservée autour des formes (en plus du jeu)
FRAME_EDGE_MM = 0.4  # distance minimale au bord intérieur du cadre


def find_font() -> Path:
    """Great Vibes si installée (scripts/install_font.py), sinon repli DejaVu (matplotlib)."""
    p = FONT_DIR / FONT_NAME
    if p.exists():
        return p
    import matplotlib

    fallback = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    if not fallback.exists():
        raise FileNotFoundError("Aucune police disponible (lancer scripts/install_font.py)")
    return fallback


# ----------------------------------------------------------------------------- texte


class _FlattenPen(BasePen):
    def __init__(self, glyph_set) -> None:
        super().__init__(glyph_set)
        self.contours: list[list[tuple[float, float]]] = []
        self._cur: list[tuple[float, float]] = []

    def _moveTo(self, pt):
        self._cur = [pt]

    def _lineTo(self, pt):
        self._cur.append(pt)

    def _curveToOne(self, p1, p2, p3):
        p0 = self._getCurrentPoint()
        for t in np.linspace(0, 1, 9)[1:]:
            u = 1 - t
            self._cur.append((
                u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
            ))

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        for t in np.linspace(0, 1, 7)[1:]:
            u = 1 - t
            self._cur.append((
                u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
            ))

    def _closePath(self):
        if len(self._cur) >= 3:
            self.contours.append(self._cur)
        self._cur = []

    _endPath = _closePath


@lru_cache(maxsize=4)
def _load_font(path: str) -> TTFont:
    return TTFont(path)


def _glyph_geometry(pen_contours: list[list[tuple[float, float]]]) -> BaseGeometry:
    polys = []
    for c in pen_contours:
        p = Polygon(c)
        if not p.is_valid:
            p = shapely.make_valid(p)
        if not p.is_empty and p.area > 0:
            ccw = Polygon(c).exterior.is_ccw
            polys.append((p, ccw))
    if not polys:
        return Polygon()
    biggest = max(polys, key=lambda t: t[0].area)[1]
    pos = unary_union([p for p, s in polys if s == biggest])
    neg = unary_union([p for p, s in polys if s != biggest])
    return pos.difference(neg)


def text_polygons(text: str, em_mm: float, font_path: Path | None = None) -> BaseGeometry:
    """Polygones du texte (Y vers le haut), taille d'em `em_mm`, origine = début de ligne."""
    font = _load_font(str(font_path or find_font()))
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    upm = font["head"].unitsPerEm
    k = em_mm / upm
    x = 0.0
    parts: list[BaseGeometry] = []
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            name = cmap.get(ord("?"), ".notdef")
        pen = _FlattenPen(gs)
        gs[name].draw(pen)
        g = _glyph_geometry(pen.contours)
        if not g.is_empty:
            parts.append(translate(affine_scale(g, k, k, origin=(0, 0)), x * k, 0))
        x += hmtx[name][0]
    return unary_union(parts) if parts else Polygon()


def _centered(geom: BaseGeometry, cx: float = 0.0, cy: float = 0.0) -> BaseGeometry:
    minx, miny, maxx, maxy = geom.bounds
    return translate(geom, cx - (minx + maxx) / 2, cy - (miny + maxy) / 2)


# ------------------------------------------------------------------------------ rose


@dataclass
class RoseShapes:
    """Formes de la rose, centrées sur le centre de leur boîte englobante (0, 0)."""

    star: BaseGeometry
    cardinals: BaseGeometry
    text: BaseGeometry

    @property
    def all(self) -> BaseGeometry:
        return unary_union([self.star, self.cardinals, self.text])

    def moved(self, dx: float, dy: float) -> RoseShapes:
        return RoseShapes(
            translate(self.star, dx, dy), translate(self.cardinals, dx, dy),
            translate(self.text, dx, dy),
        )


def _star(radius: float) -> Polygon:
    pts = []
    for k in range(16):
        ang = math.pi / 2 - k * math.pi / 8  # 0 = nord
        r = radius if k % 4 == 0 else 0.6 * radius if k % 2 == 0 else 0.2 * radius
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    return Polygon(pts)


def rose_polygons(settings: Settings, name: str) -> RoseShapes:
    """Étoile + cardinaux N E S O (si activés) + texte sous la rose, centrés sur (0,0)."""
    rs = settings.rose
    size = rs.size_mm
    font = find_font()
    cardinals: BaseGeometry = Polygon()
    if rs.show_cardinals:
        cap_h = 0.17 * size
        n_h = text_polygons("N", 1.0, font).bounds
        em = cap_h / (n_h[3] - n_h[1])
        rc = size / 2 - cap_h / 2
        radius = rc - cap_h / 2 - 0.06 * size
        letters = []
        for ch, (ux, uy) in {"N": (0, 1), "E": (1, 0), "S": (0, -1), "O": (-1, 0)}.items():
            g = text_polygons(ch, em, font)
            letters.append(_centered(g, ux * rc, uy * rc))
        cardinals = unary_union(letters)
    else:
        radius = size / 2
    star = _star(radius)
    label = rs.text if rs.text is not None else (name or settings.commune_name)
    text: BaseGeometry = Polygon()
    if label.strip():
        text = text_polygons(label.strip(), rs.text_size_mm, font)
        if not text.is_empty:
            width_max = 1.8 * size
            w = text.bounds[2] - text.bounds[0]
            if w > width_max:
                f = width_max / w
                text = affine_scale(text, f, f, origin="center")
            top = -(size / 2 + 0.08 * size)
            text = _centered(text, 0.0, 0.0)
            text = translate(text, 0, top - text.bounds[3])
    allg = unary_union([star, cardinals, text])
    minx, miny, maxx, maxy = allg.bounds
    dx, dy = -(minx + maxx) / 2, -(miny + maxy) / 2
    return RoseShapes(star, cardinals, text).moved(dx, dy)


@dataclass
class RosePlacement:
    center: tuple[float, float]  # mm, repère carte
    shapes: RoseShapes  # déjà positionnées
    pocket: BaseGeometry  # formes + jeu : à creuser
    box: Polygon  # zone réservée (vidée de tout élément)
    target: Literal["frame", "map"]  # creusée dans le cadre (A) ou dans le sol de la carte (B)
    warnings: list[str] = field(default_factory=list)


def frame_free_zone(layers: Layers2D, settings: Settings) -> Polygon | None:
    """Zone du cadre (rectangle englobant le sol) hors sol, ou None si inexistante."""
    f = settings.frame
    if not f.enabled or f.minimal_material:
        return None
    g = ground_footprint(layers, settings)
    minx, miny, maxx, maxy = g.bounds
    rect = box(minx, miny, maxx, maxy).buffer(-FRAME_EDGE_MM, join_style="mitre")
    free = rect.difference(g.buffer(f.clearance_mm + FRAME_EDGE_MM))
    polys = polygons_of(free)
    return unary_union(polys) if polys else None  # type: ignore[return-value]


def _content(layers: Layers2D) -> BaseGeometry:
    geoms = [f.geom for feats in layers.layers.values() for f in feats]
    return unary_union(geoms) if geoms else Polygon()


def _covered_area(content: BaseGeometry, rect: Polygon) -> float:
    """Aire de `content` dans le rectangle : clip_by_rect est bien plus rapide qu'une
    intersection générale ; repli sur l'intersection si GEOS échoue (anneau dégénéré)."""
    try:
        return float(shapely.area(shapely.clip_by_rect(content, *rect.bounds)))
    except shapely.errors.GEOSException:
        return float(content.intersection(rect).area)


def _box_of(shapes: RoseShapes, clearance: float) -> Polygon:
    minx, miny, maxx, maxy = shapes.all.bounds
    pad = clearance + PAD_MM
    return box(minx - pad, miny - pad, maxx + pad, maxy + pad)


def place_rose(
    layers: Layers2D, settings: Settings, name: str = "", shapes: RoseShapes | None = None
) -> RosePlacement:
    """Place la rose : manuel (`manual_xy_mm`), sinon auto = cadre libre puis zone la moins chargée."""
    rs = settings.rose
    base = shapes or rose_polygons(settings, name)
    clr = rs.clearance_mm
    bx = _box_of(base, clr)  # centré en (0,0)
    hw = (bx.bounds[2] - bx.bounds[0]) / 2
    hh = (bx.bounds[3] - bx.bounds[1]) / 2
    free = frame_free_zone(layers, settings)
    warnings: list[str] = []

    def make(cx: float, cy: float, target: Literal["frame", "map"], w: list[str]) -> RosePlacement:
        s = base.moved(cx, cy)
        return RosePlacement(
            (cx, cy), s, s.all.buffer(clr, join_style="round"), translate(bx, cx, cy), target, w
        )

    if rs.placement == "manual" and rs.manual_xy_mm is not None:
        # Placement libre : dans la carte si la zone tient dans son sol, sinon dans le cadre
        # (qui s'agrandit pour l'englober ; la carte est échancrée si la zone la chevauche).
        cx, cy = rs.manual_xy_mm
        b = translate(bx, cx, cy)
        target: Literal["frame", "map"] = "map"
        if not ground_footprint(layers, settings).contains(b):
            if settings.frame.enabled:
                target = "frame"
            else:
                warnings.append("Rose placée manuellement : la zone dépasse de la carte "
                                "(activer le cadre pour la placer en dehors)")
        return make(cx, cy, target, warnings)
    if rs.placement == "manual":
        warnings.append("Placement manuel sans coordonnées : placement automatique")

    side = max(layers.boundary.bounds[2] - layers.boundary.bounds[0],
               layers.boundary.bounds[3] - layers.boundary.bounds[1])

    # 1) cadre libre, sans agrandir le cadre
    if free is not None:
        step = max(1.0, side / 150)
        minx, miny, maxx, maxy = free.bounds
        cxs = np.arange(minx + hw, maxx - hw + 1e-9, step)
        cys = np.arange(miny + hh, maxy - hh + 1e-9, step)
        if len(cxs) and len(cys):
            gx, gy = np.meshgrid(cxs, cys)
            gx, gy = gx.ravel(), gy.ravel()
            boxes = shapely.box(gx - hw, gy - hh, gx + hw, gy + hh)
            shapely.prepare(free)
            ok = shapely.contains(free, boxes)
            if ok.any():
                gx, gy = gx[ok], gy[ok]
                fx0, fy0, fx1, fy1 = ground_footprint(layers, settings).bounds
                corners = [(fx1, fy0), (fx0, fy0), (fx1, fy1), (fx0, fy1)]
                d = np.min(
                    [np.hypot(gx - cx, gy - cy) + 1e-3 * i for i, (cx, cy) in enumerate(corners)],
                    axis=0,
                )
                i = int(np.argmin(d))
                return make(float(gx[i]), float(gy[i]), "frame", warnings)

    # 2) carte : zone qui couvre le moins de contenu, de préférence contre le bord
    step = max(2.0, side / 40)
    minx, miny, maxx, maxy = layers.boundary.bounds
    cxs = np.arange(minx + hw, maxx - hw + 1e-9, step)
    cys = np.arange(miny + hh, maxy - hh + 1e-9, step)
    if len(cxs) and len(cys):
        gx, gy = np.meshgrid(cxs, cys)
        gx, gy = gx.ravel(), gy.ravel()
        boxes = shapely.box(gx - hw, gy - hh, gx + hw, gy + hh)
        shapely.prepare(layers.boundary)
        ok = shapely.contains(layers.boundary, boxes)
        if ok.any():
            gx, gy, boxes = gx[ok], gy[ok], boxes[ok]
            content = _content(layers)
            covered = np.array([_covered_area(content, b) for b in boxes]) \
                if not content.is_empty else np.zeros(len(boxes))
            edge = shapely.distance(shapely.points(gx, gy), layers.boundary.exterior)
            cost = covered / (4 * hw * hh) + 0.004 * edge
            i = int(np.argmin(cost))
            return make(float(gx[i]), float(gy[i]), "map", warnings)

    c = layers.boundary.representative_point()
    warnings.append("La rose ne tient pas dans la carte : placée au centre, vérifier sa taille")
    return make(c.x, c.y, "map", warnings)


def rose_footprint(footprint: Polygon, placement: RosePlacement | None) -> tuple[Polygon, list[str]]:
    """Sol de la carte échancré par la zone de la rose quand celle-ci est logée dans le cadre."""
    if placement is None or placement.target != "frame" or not placement.box.intersects(footprint):
        return footprint, []
    parts = sorted(polygons_of(footprint.difference(placement.box)), key=lambda p: p.area)
    if not parts:
        raise ValueError("La zone de la rose recouvre toute la carte : réduire sa taille")
    warnings = []
    if len(parts) > 1:
        warnings.append("La zone de la rose coupe la carte en morceaux : seul le plus grand est gardé")
    return parts[-1], warnings


def rose_clears_map(footprint: Polygon, placement: RosePlacement | None) -> bool:
    """Vrai si la zone de la rose doit être vidée des éléments de la carte."""
    return placement is not None and (
        placement.target == "map" or placement.box.intersects(footprint)
    )


def apply_rose_zone(layers: Layers2D, zone: BaseGeometry) -> Layers2D:
    """Vide la zone réservée de tous les éléments des couches (copie)."""
    out: dict[str, list[Feature]] = {}
    for lid, feats in layers.layers.items():
        new: list[Feature] = []
        for f in feats:
            g = f.geom.difference(zone)
            for p in polygons_of(g):
                if p.area > 1e-6:
                    new.append(Feature(p, dict(f.props)))
        out[lid] = new
    return Layers2D(layers.boundary, layers.scale, out, list(layers.warnings))


__all__ = [
    "RosePlacement", "RoseShapes", "apply_rose_zone", "find_font",
    "frame_free_zone", "place_rose", "rose_clears_map", "rose_footprint", "rose_polygons",
    "text_polygons",
]
