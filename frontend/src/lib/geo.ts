import { api, ApiError, type AddressHit, type CommuneInfo, type Preview2D } from "../api/client";

/** Couche de l'aperçu 2D qui contient le bâtiment mis en avant (sorti de la couche des bâtiments). */
export const HIGHLIGHT_LAYER_ID = "highlight";

type Ring = number[][];

/** lon/lat -> mm carte (approximation équirectangulaire autour du centre de la commune). */
export function lonLatToMm(
  lonlat: [number, number],
  center: [number, number],
  scaleMmPerM: number,
): [number, number] {
  const [lon, lat] = lonlat;
  const [lon0, lat0] = center;
  const xm = (lon - lon0) * 111_320 * Math.cos((lat0 * Math.PI) / 180);
  const ym = (lat - lat0) * 110_574;
  return [xm * scaleMmPerM, ym * scaleMmPerM];
}

/**
 * Position (mm) d'une adresse sur la carte : exacte via Lambert 93 quand l'API la fournit
 * (même projection et même origine que la carte), sinon approximation équirectangulaire.
 */
export function addressToMm(hit: AddressHit, info: CommuneInfo, preview: Preview2D): [number, number] {
  const k = preview.scale_mm_per_m;
  const o = preview.origin_l93;
  if (o && hit.x_l93 != null && hit.y_l93 != null) return [(hit.x_l93 - o[0]) * k, (hit.y_l93 - o[1]) * k];
  // Serveur sans Lambert 93 : approximation (décalée de plusieurs centaines de m sur une
  // grande commune), seulement pour centrer la vue.
  return lonLatToMm([hit.lon, hit.lat], info.center_lonlat, k);
}

function inRing(x: number, y: number, ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[i] as number[];
    const b = ring[j] as number[];
    const [xi, yi] = [a[0] as number, a[1] as number];
    const [xj, yj] = [b[0] as number, b[1] as number];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function inPolygon(x: number, y: number, rings: Ring[]): boolean {
  const [outer, ...holes] = rings;
  if (!outer || !inRing(x, y, outer)) return false;
  return !holes.some((h) => inRing(x, y, h));
}

export function pointInGeometry(x: number, y: number, geom: { type?: unknown; coordinates?: unknown }): boolean {
  if (geom.type === "Polygon") return inPolygon(x, y, geom.coordinates as Ring[]);
  if (geom.type === "MultiPolygon")
    return (geom.coordinates as Ring[][]).some((p) => inPolygon(x, y, p));
  return false;
}

/** osm_id du bâtiment contenant (ou le plus proche de) un point en mm. */
export function findBuildingAt(
  preview: Preview2D,
  info: CommuneInfo,
  x: number,
  y: number,
): string | null {
  const ids = new Set(info.layers.filter((l) => l.group === "buildings").map((l) => l.id));
  ids.add(HIGHLIGHT_LAYER_ID);
  for (const layer of preview.layers) {
    if (!ids.has(layer.id)) continue;
    for (const f of layer.features) {
      const id = f.properties?.osm_id;
      if (typeof id === "string" && pointInGeometry(x, y, f.geometry)) return id;
    }
  }
  return null;
}

/** Emprise [xmin, ymin, xmax, ymax] d'une géométrie GeoJSON (mm). */
export function geometryBounds(geom: { coordinates?: unknown }): [number, number, number, number] | null {
  let b: [number, number, number, number] | null = null;
  const walk = (c: unknown) => {
    if (Array.isArray(c) && typeof c[0] === "number") {
      const [x, y] = c as [number, number];
      b = b ? [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)] : [x, y, x, y];
    } else if (Array.isArray(c)) c.forEach(walk);
  };
  walk(geom.coordinates);
  return b;
}

export const STALE_SERVER_MSG =
  "Le serveur Cartogen n'est pas à jour : fermez la fenêtre de start.bat puis relancez-le.";

/**
 * osm_id du bâtiment au point (mm carte), d'après les contours OSM réels côté serveur : les
 * emprises de l'aperçu sont élargies pour l'impression et, en centre-ville, celles de maisons
 * mitoyennes se recouvrent. Pas de repli silencieux sur l'aperçu : il se tromperait de
 * plusieurs centaines de mètres sur une grande commune.
 */
export async function pickBuilding(
  insee: string,
  preview: Preview2D,
  x: number,
  y: number,
  maxDistM: number,
): Promise<string | null> {
  const o = preview.origin_l93;
  if (!o) throw new ApiError(STALE_SERVER_MSG, 0);
  const k = preview.scale_mm_per_m;
  try {
    return (await api.buildingAt(insee, o[0] + x / k, o[1] + y / k, maxDistM)).osm_id;
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 405)) throw new ApiError(STALE_SERVER_MSG, e.status);
    throw e;
  }
}
