import type { Filament, LayerSetting, Settings } from "../api/client";
import {
  DEFAULT_FRAME,
  DEFAULT_HIGHLIGHT,
  DEFAULT_MAP,
  DEFAULT_ROSE,
  FALLBACK_FILAMENTS,
  MIN_LINE_WIDTH_MM,
  SETTINGS_VERSION,
} from "./defaults";

export const PRESET_FORMAT = "cartogen-preset";

export interface PresetFile {
  format: typeof PRESET_FORMAT;
  version: number;
  saved_at: string;
  settings: Settings;
}

export class PresetError extends Error {}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

/** Fusionne `src` sur `base` en ne gardant que les clés connues, avec le type du défaut. */
function mergeKnown<T extends object>(base: T, src: unknown): T {
  const out: Obj = { ...(base as Obj) };
  if (!isObj(src)) return out as T;
  for (const key of Object.keys(base)) {
    const v = src[key];
    const d = (base as Obj)[key];
    if (v === undefined) continue;
    if (v === null) {
      out[key] = null;
    } else if (typeof d === typeof v || d === null) {
      out[key] = v;
    } else if (Array.isArray(d) && Array.isArray(v)) {
      out[key] = v;
    }
  }
  return out as T;
}

function parseFilament(v: unknown): Filament | null {
  if (!isObj(v) || typeof v.code !== "string" || typeof v.color !== "string") return null;
  return {
    code: v.code,
    name: typeof v.name === "string" ? v.name : v.code,
    color: v.color,
    type: v.type === "PETG" ? "PETG" : "PLA",
    density: typeof v.density === "number" && v.density > 0 ? v.density : 1.24,
  };
}

function parseLayer(v: unknown): LayerSetting | null {
  if (!isObj(v) || typeof v.id !== "string" || typeof v.filament !== "string") return null;
  const mode = v.mode === "recessed" || v.mode === "raised" ? v.mode : "flush";
  const num = (x: unknown, d: number) => (typeof x === "number" && Number.isFinite(x) ? x : d);
  return {
    id: v.id,
    enabled: v.enabled !== false,
    filament: v.filament,
    mode,
    depth_mm: num(v.depth_mm, 0.6),
    height_mm: num(v.height_mm, 0.4),
    width_mm: typeof v.width_mm === "number" ? v.width_mm : null,
    priority: Math.round(num(v.priority, 0)),
  };
}

/** Préréglage versionné prêt à être sérialisé. */
export function toPreset(settings: Settings, now: Date = new Date()): PresetFile {
  return {
    format: PRESET_FORMAT,
    version: SETTINGS_VERSION,
    saved_at: now.toISOString(),
    settings: structuredClone(settings),
  };
}

/** Convertit un JSON de préréglage (éventuellement ancien/incomplet) en Settings complets. */
export function fromPreset(raw: unknown): Settings {
  if (!isObj(raw)) throw new PresetError("Fichier de préréglage invalide.");
  let src: unknown = raw;
  if (raw.format === PRESET_FORMAT) {
    if (typeof raw.version === "number" && raw.version > SETTINGS_VERSION) {
      throw new PresetError(
        `Préréglage trop récent (version ${raw.version}) : cette application gère jusqu'à la version ${SETTINGS_VERSION}.`,
      );
    }
    src = raw.settings;
  }
  if (!isObj(src) || typeof src.insee !== "string") {
    throw new PresetError("Préréglage invalide : code INSEE manquant.");
  }
  const filaments = (Array.isArray(src.filaments) ? src.filaments : [])
    .map(parseFilament)
    .filter((f): f is Filament => f !== null);
  const layers = (Array.isArray(src.layers) ? src.layers : [])
    .map(parseLayer)
    .filter((l): l is LayerSetting => l !== null);
  const rose = mergeKnown(DEFAULT_ROSE, src.rose);
  const xy = isObj(src.rose) ? src.rose.manual_xy_mm : null;
  rose.manual_xy_mm =
    Array.isArray(xy) && xy.length === 2 && xy.every((n) => typeof n === "number")
      ? [xy[0] as number, xy[1] as number]
      : null;
  return {
    version: SETTINGS_VERSION,
    insee: src.insee,
    commune_name: typeof src.commune_name === "string" ? src.commune_name : "",
    layers,
    filaments: filaments.length ? filaments : FALLBACK_FILAMENTS.map((f) => ({ ...f })),
    highlight: mergeKnown(DEFAULT_HIGHLIGHT, src.highlight),
    map: mergeKnown(DEFAULT_MAP, src.map),
    frame: mergeKnown(DEFAULT_FRAME, src.frame),
    rose,
  };
}

export function parsePresetText(text: string): Settings {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new PresetError("Le fichier n'est pas un JSON valide.");
  }
  return fromPreset(raw);
}

/** Réglages tels qu'envoyés à l'API : nettoyés (largeurs minimales, texte vide -> nom de commune). */
export function toApiSettings(s: Settings): Settings {
  return {
    ...s,
    layers: s.layers.map((l) => ({
      ...l,
      width_mm: l.width_mm == null ? null : Math.max(MIN_LINE_WIDTH_MM, l.width_mm),
    })),
    rose: {
      ...s.rose,
      text: s.rose.text && s.rose.text.trim() ? s.rose.text.trim() : null,
      manual_xy_mm: s.rose.placement === "manual" ? s.rose.manual_xy_mm : null,
    },
  };
}
