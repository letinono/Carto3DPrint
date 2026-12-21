/**
 * Données et gestionnaire d'API factices (dev et tests uniquement, jamais livrés en production).
 * Reproduit les contrats de backend/cartogen/schemas.py.
 */
import type {
  AddressHit,
  CommuneInfo,
  CommuneSuggestion,
  Filament,
  GenerateResponse,
  Preview2D,
  Settings,
} from "../src/api/client";

export const MOCK_FILAMENTS: Filament[] = [
  { code: "13103", name: "Rouge", color: "#C12E1F", type: "PLA", density: 1.24 },
  { code: "10102", name: "Blanc", color: "#FFFFFF", type: "PLA", density: 1.24 },
  { code: "30503", name: "Vert", color: "#3F8E43", type: "PETG", density: 1.27 },
  { code: "11603", name: "Bleu", color: "#0A2989", type: "PLA", density: 1.24 },
  { code: "13504", name: "Gris", color: "#9B9EA0", type: "PLA", density: 1.24 },
  { code: "10401", name: "Noir", color: "#000000", type: "PLA", density: 1.24 },
];

export const MOCK_COMMUNES: CommuneSuggestion[] = [
  { insee: "93055", name: "Pantin", postcode: "93500", context: "93, Seine-Saint-Denis", lon: 2.4, lat: 48.894 },
  { insee: "93001", name: "Aubervilliers", postcode: "93300", context: "93, Seine-Saint-Denis", lon: 2.38, lat: 48.91 },
  { insee: "75056", name: "Paris", postcode: "75001", context: "75, Paris", lon: 2.35, lat: 48.85 },
];

export const MOCK_INFO: CommuneInfo = {
  insee: "93055",
  name: "Pantin",
  center_lonlat: [2.4, 48.894],
  width_m: 2400,
  height_m: 1800,
  from_cache: false,
  attribution: "© les contributeurs OpenStreetMap, ODbL",
  layers: [
    { id: "buildings", label: "Bâtiments", group: "buildings", count: 24, default_color: "#E8E0D0", default_mode: "raised", default_priority: 50, default_width_mm: null, is_line: false },
    { id: "roads_main", label: "Routes principales", group: "roads", count: 6, default_color: "#9B9EA0", default_mode: "flush", default_priority: 30, default_width_mm: 1.6, is_line: true },
    { id: "roads_minor", label: "Rues", group: "roads", count: 12, default_color: "#FFFFFF", default_mode: "flush", default_priority: 25, default_width_mm: 0.8, is_line: true },
    { id: "water", label: "Eau", group: "water", count: 2, default_color: "#0A2989", default_mode: "recessed", default_priority: 10, default_width_mm: null, is_line: false },
    { id: "parks", label: "Parcs", group: "vegetation", count: 3, default_color: "#3F8E43", default_mode: "flush", default_priority: 5, default_width_mm: null, is_line: false },
  ],
};

const rect = (x0: number, y0: number, x1: number, y1: number) => ({
  type: "Polygon",
  coordinates: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
});

export function mockPreview(s: Settings): Preview2D {
  const W = 160;
  const H = 120;
  const enabled = new Map(s.layers.filter((l) => l.enabled).map((l) => [l.id, l]));
  const layers = [...enabled.values()]
    .sort((a, b) => a.priority - b.priority)
    .map((l) => {
      const features = [] as Preview2D["layers"][number]["features"];
      if (l.id === "buildings") {
        for (let i = 0; i < 6; i++)
          for (let j = 0; j < 4; j++) {
            const x = -70 + i * 22;
            const y = -50 + j * 22;
            features.push({
              type: "Feature",
              geometry: rect(x, y, x + 14, y + 14),
              properties: { osm_id: `way/${100 + i * 4 + j}`, height_m: 6 + ((i + j) % 4) * 4 },
            });
          }
      } else if (l.id === "water") {
        features.push({ type: "Feature", geometry: rect(-80, -60, -50, -30), properties: {} });
      } else if (l.id === "parks") {
        features.push({ type: "Feature", geometry: rect(40, 20, 78, 58), properties: {} });
      } else {
        const w = (l.width_mm ?? 1) / 2;
        features.push({ type: "Feature", geometry: rect(-80, -w, 80, w), properties: {} });
      }
      return { id: l.id, features };
    });
  const [cx, cy] = s.rose.placement === "manual" && s.rose.manual_xy_mm ? s.rose.manual_xy_mm : [55, -42];
  const r = s.rose.size_mm / 2;
  return {
    boundary: rect(-W / 2, -H / 2, W / 2, H / 2),
    scale_mm_per_m: s.map.building_scale_mm_per_m,
    size_mm: [W, H],
    layers,
    frame_outline: s.frame.enabled ? rect(-W / 2 - s.frame.margin_mm, -H / 2 - s.frame.margin_mm, W / 2 + s.frame.margin_mm, H / 2 + s.frame.margin_mm) : null,
    rose_box: s.rose.enabled ? rect(cx - r, cy - r / 1.5, cx + r, cy + r / 1.5) : null,
    rose_center: s.rose.enabled ? [cx, cy] : null,
    origin_l93: [652000, 6862000],
    warnings: [],
  };
}

export function mockGenerate(s: Settings, jobId = "mock-job"): GenerateResponse {
  const cadre = s.frame.enabled;
  const rose = s.rose.enabled;
  const parts: GenerateResponse["parts"] = [
    { file: "B", name: "carte/sol", filament: s.map.ground_filament, color: "#FFFFFF", slot: 1, glb_node: "carte/sol" },
    { file: "B", name: "carte/batiments", filament: s.map.building_filament, color: "#E8E0D0", slot: 2, glb_node: "carte/batiments" },
    { file: "B", name: "carte/mise-en-avant", filament: s.highlight.filament, color: "#C12E1F", slot: 3, glb_node: "carte/mise-en-avant" },
  ];
  if (cadre) parts.push({ file: "A", name: "cadre/bordure", filament: s.frame.filament, color: "#000000", slot: 1, glb_node: "cadre/bordure" });
  if (rose) parts.push({ file: "C", name: "rose/texte", filament: s.rose.filament, color: "#000000", slot: 1, glb_node: "rose/texte" });
  const quantities = parts.map((p, i) => ({
    file: p.file,
    part: p.name,
    filament: p.filament,
    volume_mm3: 12000 + i * 3500,
    grams: 14.9 + i * 4.3,
    meters: 6.2 + i * 1.8,
  }));
  const codes = (f: string) => [...new Set(parts.filter((p) => p.file === f).map((p) => p.filament))];
  const mk = (file: "A" | "B" | "C", label: string) => ({
    file,
    label,
    filaments: codes(file),
    n_filaments: codes(file).length,
    over_ams_limit: codes(file).length > 4,
  });
  return {
    job_id: jobId,
    parts,
    files: [mk("A", "Cadre"), mk("B", "Carte"), mk("C", "Rose")].filter((f) => f.n_filaments > 0),
    quantities,
    total_grams: quantities.reduce((a, q) => a + q.grams, 0),
    total_meters: quantities.reduce((a, q) => a + q.meters, 0),
    glb_url: `/api/jobs/${jobId}/scene.glb`,
    png_url: `/api/jobs/${jobId}/preview.png`,
    files_urls: { A: `/api/jobs/${jobId}/A.3mf`, B: `/api/jobs/${jobId}/B.3mf`, C: `/api/jobs/${jobId}/C.3mf` },
    warnings: [],
    non_manifold_edges: {},
    attribution: "© les contributeurs OpenStreetMap, ODbL",
  };
}

export const MOCK_ADDRESSES: AddressHit[] = [
  { label: "1 Place de la Mairie, 93500 Pantin", lon: 2.4, lat: 48.894, insee: "93055" },
];

export interface MockResponse {
  status: number;
  body: unknown;
}

/** Routeur factice partagé par le serveur de dev et les tests. */
export function handleMock(method: string, url: string, body?: unknown): MockResponse {
  const u = new URL(url, "http://mock");
  const p = u.pathname;
  if (method === "GET" && p === "/api/communes") {
    const q = (u.searchParams.get("q") ?? "").toLowerCase();
    return { status: 200, body: MOCK_COMMUNES.filter((c) => c.name.toLowerCase().includes(q)) };
  }
  if (method === "GET" && p === "/api/addresses") return { status: 200, body: MOCK_ADDRESSES };
  if (method === "POST" && p.startsWith("/api/load/")) {
    const insee = p.split("/").pop() ?? "";
    if (insee === "00000") return { status: 502, body: { detail: "Overpass indisponible, réessayez plus tard." } };
    return { status: 200, body: { ...MOCK_INFO, insee } };
  }
  if (method === "GET" && /^\/api\/import\/[^/]+\/query$/.test(p)) {
    const insee = p.split("/")[3] ?? "";
    const query = `[out:json];rel["ref:INSEE"="${insee}"];out geom;`;
    return {
      status: 200,
      body: {
        insee,
        query,
        overpass_turbo_url: `https://overpass-turbo.eu/?Q=${encodeURIComponent(query)}`,
        download_urls: [`https://overpass-api.de/api/interpreter?data=${encodeURIComponent(query)}`],
      },
    };
  }
  if (method === "POST" && p.startsWith("/api/import/")) {
    const insee = p.split("/").pop() ?? "";
    if (insee === "00000") return { status: 422, body: { detail: "Le fichier ne contient pas la frontière de la commune INSEE 00000." } };
    return { status: 200, body: { ...MOCK_INFO, insee, from_cache: false } };
  }
  if (method === "GET" && p === "/api/filaments/defaults") return { status: 200, body: MOCK_FILAMENTS };
  if (method === "POST" && p === "/api/preview2d") return { status: 200, body: mockPreview(body as Settings) };
  if (method === "POST" && p === "/api/generate") return { status: 200, body: mockGenerate(body as Settings) };
  return { status: 404, body: { detail: "Introuvable" } };
}
