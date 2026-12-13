"""Rendu isométrique hors écran sans GPU : rastériseur numpy à z-buffer (suréchantillonné 2x)."""
from __future__ import annotations

import io

import numpy as np
from matplotlib.image import imsave

from .glb import hex_to_rgba
from .schemas import Filament
from .types import Scene

_ELEVATION = np.radians(35.0)
_AZIMUTH = np.radians(45.0)
_SS = 2  # suréchantillonnage
_MAX_EDGE_PX = 14.0  # (pixels suréchantillonnés) arête max avant subdivision
_BACKGROUND = np.array([0xF4, 0xF5, 0xF7], dtype=np.float64) / 255


def _camera() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(droite, haut, vers_caméra) ; caméra au sud-ouest, au-dessus (Z vers le haut)."""
    e = np.array(
        [-np.cos(_ELEVATION) * np.sin(_AZIMUTH), -np.cos(_ELEVATION) * np.cos(_AZIMUTH),
         np.sin(_ELEVATION)]
    )
    right = np.array([np.cos(_AZIMUTH), -np.sin(_AZIMUTH), 0.0])
    up = np.cross(e, right)
    if up[2] < 0:
        up = -up
    return right, up, e


def _subdivide(tris: np.ndarray, cols: np.ndarray, scale: float):
    """Coupe les triangles (n,3,3) dont l'arête écran la plus longue dépasse le seuil."""
    right, up, _ = _camera()
    for _ in range(24):
        sx, sy = tris @ right * scale, tris @ up * scale
        d = np.stack(
            [np.hypot(sx[:, i] - sx[:, (i + 1) % 3], sy[:, i] - sy[:, (i + 1) % 3])
             for i in range(3)], axis=1)
        big = d.max(axis=1) > _MAX_EDGE_PX
        if not big.any():
            break
        t, c, dd = tris[big], cols[big], d[big]
        k = dd.argmax(axis=1)
        idx = np.arange(len(t))
        a, b, o = t[idx, k], t[idx, (k + 1) % 3], t[idx, (k + 2) % 3]
        m = (a + b) / 2
        tris = np.concatenate([tris[~big], np.stack([a, m, o], 1), np.stack([m, b, o], 1)])
        cols = np.concatenate([cols[~big], c, c])
    return tris, cols


def _rasterize(sx, sy, depth, w, h, chunk=20000):
    """z-buffer : renvoie l'indice du triangle visible par pixel (-1 = fond)."""
    n = len(sx)
    zbuf = np.full(w * h, -np.inf)
    idbuf = np.full(w * h, -1, dtype=np.int64)
    for s in range(0, n, chunk):
        X, Y, Z = sx[s:s + chunk], sy[s:s + chunk], depth[s:s + chunk]
        x0 = np.maximum(np.floor(X.min(1) - 0.5).astype(np.int64) + 1, 0)
        y0 = np.maximum(np.floor(Y.min(1) - 0.5).astype(np.int64) + 1, 0)
        x1 = np.minimum(np.ceil(X.max(1) - 0.5).astype(np.int64), w - 1)
        y1 = np.minimum(np.ceil(Y.max(1) - 0.5).astype(np.int64), h - 1)
        den = (Y[:, 1] - Y[:, 2]) * (X[:, 0] - X[:, 2]) + (X[:, 2] - X[:, 1]) * (Y[:, 0] - Y[:, 2])
        valid = (np.abs(den) > 1e-12) & (x1 >= x0) & (y1 >= y0)
        if not valid.any():
            continue
        tid = np.nonzero(valid)[0]
        X, Y, Z, den = X[tid], Y[tid], Z[tid], den[tid]
        x0, y0, x1, y1 = x0[tid], y0[tid], x1[tid], y1[tid]
        gw, gh = int((x1 - x0).max()) + 1, int((y1 - y0).max()) + 1
        pix_l, z_l, id_l = [], [], []
        eps = -1e-9
        for dy in range(gh):
            py = y0 + dy
            for dx in range(gw):
                px = x0 + dx
                ok = (px <= x1) & (py <= y1)
                fx, fy = px + 0.5, py + 0.5
                l0 = ((Y[:, 1] - Y[:, 2]) * (fx - X[:, 2]) + (X[:, 2] - X[:, 1]) * (fy - Y[:, 2])) / den
                l1 = ((Y[:, 2] - Y[:, 0]) * (fx - X[:, 2]) + (X[:, 0] - X[:, 2]) * (fy - Y[:, 2])) / den
                l2 = 1 - l0 - l1
                ok &= (l0 >= eps) & (l1 >= eps) & (l2 >= eps)
                if not ok.any():
                    continue
                pix_l.append((py * w + px)[ok])
                z_l.append((l0 * Z[:, 0] + l1 * Z[:, 1] + l2 * Z[:, 2])[ok])
                id_l.append(tid[ok] + s)
        if not pix_l:
            continue
        pix, z, ids = np.concatenate(pix_l), np.concatenate(z_l), np.concatenate(id_l)
        order = np.lexsort((z, pix))  # par pixel, profondeur croissante : le dernier gagne
        pix, z, ids = pix[order], z[order], ids[order]
        last = np.r_[pix[1:] != pix[:-1], True]
        pix, z, ids = pix[last], z[last], ids[last]
        better = z > zbuf[pix]
        zbuf[pix[better]] = z[better]
        idbuf[pix[better]] = ids[better]
    return idbuf


def render_png(
    scene: Scene, filaments: list[Filament], width: int = 1200, height: int = 900
) -> bytes:
    colors = {f.code: f.color for f in filaments}
    right, up, to_cam = _camera()
    tri_list, col_list = [], []
    for p in scene.parts:
        if len(p.faces) == 0:
            continue
        v = np.asarray(p.vertices, dtype=np.float64)
        t = v[np.asarray(p.faces, dtype=np.int64)]
        rgb = np.array(hex_to_rgba(colors.get(p.filament, "#CCCCCC"))[:3], dtype=np.float64) / 255
        tri_list.append(t)
        col_list.append(np.tile(rgb, (len(t), 1)))

    img = np.tile(_BACKGROUND, (height * _SS, width * _SS, 1))
    if tri_list:
        tris = np.concatenate(tri_list)
        cols = np.concatenate(col_list)
        allp = tris.reshape(-1, 3)
        xs, ys = allp @ right, allp @ up
        span = max(xs.max() - xs.min(), (ys.max() - ys.min()) * width / height, 1e-9)
        scale = 0.9 * width * _SS / span
        tris, cols = _subdivide(tris, cols, scale)
        # éclairage lambertien à deux faces
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        n = n / np.where(ln == 0, 1, ln)
        light = to_cam + 0.5 * up - 0.6 * right
        light /= np.linalg.norm(light)
        shade = (0.40 + 0.60 * np.abs(n @ light))[:, None]
        face_cols = np.clip(cols * shade, 0, 1)
        cx, cy = (xs.max() + xs.min()) / 2, (ys.max() + ys.min()) / 2
        sx = (tris @ right - cx) * scale + width * _SS / 2
        sy = height * _SS / 2 - (tris @ up - cy) * scale
        depth = tris @ to_cam
        ids = _rasterize(sx, sy, depth, width * _SS, height * _SS).reshape(height * _SS, width * _SS)
        hit = ids >= 0
        img[hit] = face_cols[ids[hit]]
    small = img.reshape(height, _SS, width, _SS, 3).mean(axis=(1, 3))
    buf = io.BytesIO()
    imsave(buf, np.clip(small, 0, 1), format="png")
    return buf.getvalue()
