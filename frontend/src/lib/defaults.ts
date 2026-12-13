import type {
  CommuneInfo,
  Filament,
  FrameSettings,
  HighlightSettings,
  LayerInfo,
  LayerSetting,
  MapSettings,
  RoseSettings,
  Settings,
} from "../api/client";

export const MIN_LINE_WIDTH_MM = 0.4;
export const SETTINGS_VERSION = 1;

/** Copie de secours (miroir de DEFAULT_FILAMENTS du backend) si /api/filaments/defaults échoue. */
export const FALLBACK_FILAMENTS: Filament[] = [
  { code: "13103", name: "Rouge", color: "#C12E1F", type: "PLA", density: 1.24 },
  { code: "10102", name: "Blanc", color: "#FFFFFF", type: "PLA", density: 1.24 },
  { code: "30503", name: "Vert", color: "#3F8E43", type: "PETG", density: 1.27 },
  { code: "11603", name: "Bleu", color: "#0A2989", type: "PLA", density: 1.24 },
  { code: "13504", name: "Gris", color: "#9B9EA0", type: "PLA", density: 1.24 },
  { code: "10401", name: "Noir", color: "#000000", type: "PLA", density: 1.24 },
];

export const DEFAULT_HIGHLIGHT: HighlightSettings = {
  osm_id: null,
  filament: "13103",
  extra_height_mm: 2,
  address: null,
};

export const DEFAULT_MAP: MapSettings = {
  relief: false,
  vertical_exaggeration: 1.5,
  max_size_mm: 200,
  ground_thickness_mm: 2,
  ground_filament: "10102",
  nozzle_mm: 0.4,
  layer_height_mm: 0.2,
  building_scale_mm_per_m: 0.15,
  building_cap_mm: 6,
  building_dilation_mm: 0.4,
  building_default_height_m: 9,
  building_filament: "10102",
};

export const DEFAULT_FRAME: FrameSettings = {
  enabled: true,
  filament: "10401",
  margin_mm: 3,
  base_thickness_mm: 0.8,
  clearance_mm: 0.25,
  border_height_mm: 1.5,
  minimal_material: false,
};

export const DEFAULT_ROSE: RoseSettings = {
  enabled: true,
  text: null,
  font: "great-vibes",
  show_cardinals: true,
  size_mm: 30,
  text_size_mm: 8,
  filament: "10401",
  placement: "auto",
  manual_xy_mm: null,
  recess_mm: 0.4,
  clearance_mm: 0.2,
};

export function defaultSettings(filaments: Filament[] = FALLBACK_FILAMENTS): Settings {
  return {
    version: SETTINGS_VERSION,
    insee: "",
    commune_name: "",
    layers: [],
    filaments: filaments.map((f) => ({ ...f })),
    highlight: { ...DEFAULT_HIGHLIGHT },
    map: { ...DEFAULT_MAP },
    frame: { ...DEFAULT_FRAME },
    rose: { ...DEFAULT_ROSE },
  };
}

function hexToRgb(hex: string): [number, number, number] | null {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m || !m[1]) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Code du filament dont la couleur est la plus proche de `color` (distance RVB). */
export function nearestFilament(color: string, filaments: Filament[]): string {
  const target = hexToRgb(color);
  const first = filaments[0];
  if (!first) return "";
  if (!target) return first.code;
  let best = first.code;
  let bestD = Infinity;
  for (const f of filaments) {
    const c = hexToRgb(f.color);
    if (!c) continue;
    const d = (c[0] - target[0]) ** 2 + (c[1] - target[1]) ** 2 + (c[2] - target[2]) ** 2;
    if (d < bestD) {
      bestD = d;
      best = f.code;
    }
  }
  return best;
}

/** Filament par défaut selon le groupe de couche (si le code existe dans la table). */
const GROUP_FILAMENT: Record<string, string> = {
  roads: "10401",
  rail: "10401",
  water: "11603",
  vegetation: "30503",
  parking: "13504",
  plazas: "13504",
};

export function layerSettingFromInfo(info: LayerInfo, filaments: Filament[]): LayerSetting {
  const byGroup = GROUP_FILAMENT[info.group];
  const filament =
    byGroup && filaments.some((f) => f.code === byGroup)
      ? byGroup
      : nearestFilament(info.default_color, filaments);
  return {
    id: info.id,
    enabled: info.count > 0,
    filament,
    mode: info.default_mode,
    depth_mm: 0.6,
    height_mm: 0.4,
    width_mm: info.is_line ? Math.max(MIN_LINE_WIDTH_MM, info.default_width_mm ?? 1) : null,
    priority: info.default_priority,
  };
}

/** Réglages de couches issus d'un chargement, triés du plus prioritaire (devant) au moins. */
export function layersFromCommune(info: CommuneInfo, filaments: Filament[]): LayerSetting[] {
  return info.layers
    .map((l) => layerSettingFromInfo(l, filaments))
    .sort((a, b) => b.priority - a.priority);
}
