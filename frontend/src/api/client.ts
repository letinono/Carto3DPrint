import type { components } from "./types";

type S = components["schemas"];
// Les champs à valeur par défaut sont optionnels dans l'OpenAPI d'entrée ; le frontend envoie toujours des objets complets.

export type CommuneSuggestion = S["CommuneSuggestion"];
export type AddressHit = S["AddressHit"];
export type BuildingHit = S["BuildingHit"];
export type CommuneInfo = S["CommuneInfo"];
export type ImportQuery = S["ImportQuery"];
export type LayerInfo = S["LayerInfo"];
export type LayerSetting = Omit<Required<S["LayerSetting"]>, "width_mm"> & { width_mm: number | null };
export type Filament = Required<S["Filament"]>;
export type Settings = Omit<
  Required<S["Settings"]>,
  "layers" | "filaments" | "highlight" | "map" | "frame" | "rose"
> & {
  layers: LayerSetting[];
  filaments: Filament[];
  highlight: HighlightSettings;
  map: MapSettings;
  frame: FrameSettings;
  rose: RoseSettings;
};
export type HighlightSettings = Required<S["HighlightSettings"]>;
export type MapSettings = Required<S["MapSettings"]>;
export type FrameSettings = Required<S["FrameSettings"]>;
export type RoseSettings = Required<S["RoseSettings"]>;
export type Preview2D = Required<S["Preview2D"]>;
export type LayerGeoJSON = S["LayerGeoJSON"];
export type GenerateResponse = Required<S["GenerateResponse"]>;
export type PartInfo = S["PartInfo"];
export type PartQuantity = S["PartQuantity"];
export type FileSummary = S["FileSummary"];
export type LayerMode = LayerSetting["mode"];
export type LayerGroup = LayerInfo["group"];
export type FileId = FileSummary["file"];

export const ATTRIBUTION = "© les contributeurs OpenStreetMap, ODbL · IGN · Base Adresse Nationale";

/** Erreur d'API avec message prêt à afficher (en français). */
export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailToText(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        if (d && typeof d === "object" && "msg" in d) {
          const loc = Array.isArray((d as { loc?: unknown[] }).loc)
            ? ((d as { loc: unknown[] }).loc.slice(1).join(".") + " : ")
            : "";
          return loc + String((d as { msg: unknown }).msg);
        }
        return JSON.stringify(d);
      })
      .join(" ; ");
  }
  return null;
}

export async function request<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError("Impossible de joindre le serveur Cartogen. Vérifiez qu'il est démarré.", 0);
  }
  if (!res.ok) {
    let msg: string | null = null;
    try {
      const body = (await res.json()) as { detail?: unknown };
      msg = detailToText(body.detail);
    } catch {
      /* corps non JSON */
    }
    if (!msg) {
      msg =
        res.status === 501
          ? "Cette fonction n'est pas encore disponible côté serveur."
          : res.status === 404
            ? "Ressource introuvable."
            : res.status >= 500
              ? "Erreur interne du serveur."
              : `Requête refusée (code ${res.status}).`;
    }
    throw new ApiError(msg, res.status);
  }
  return (await res.json()) as T;
}

const json = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export const api = {
  communes: (q: string, signal?: AbortSignal) =>
    request<CommuneSuggestion[]>(`/api/communes?q=${encodeURIComponent(q)}`, { signal }),
  addresses: (q: string, insee?: string, signal?: AbortSignal) =>
    request<AddressHit[]>(
      `/api/addresses?q=${encodeURIComponent(q)}${insee ? `&insee=${encodeURIComponent(insee)}` : ""}`,
      { signal },
    ),
  buildingAt: (insee: string, xL93: number, yL93: number, maxDistM: number, signal?: AbortSignal) =>
    request<BuildingHit>(
      `/api/building_at/${encodeURIComponent(insee)}?x=${xL93}&y=${yL93}&max_dist_m=${maxDistM}`,
      { signal },
    ),
  load: (insee: string, force = false) =>
    request<CommuneInfo>(`/api/load/${encodeURIComponent(insee)}?force=${force}`, { method: "POST" }),
  importQuery: (insee: string, signal?: AbortSignal) =>
    request<ImportQuery>(`/api/import/${encodeURIComponent(insee)}/query`, { signal }),
  importFile: (insee: string, file: Blob) =>
    request<CommuneInfo>(`/api/import/${encodeURIComponent(insee)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: file,
    }),
  filamentDefaults: () => request<Filament[]>("/api/filaments/defaults"),
  preview2d: (settings: Settings, signal?: AbortSignal) =>
    request<Preview2D>("/api/preview2d", json(settings, signal)),
  generate: (settings: Settings, signal?: AbortSignal) =>
    request<GenerateResponse>("/api/generate", json(settings, signal)),
};

export const jobFileUrl = (jobId: string, name: "A.3mf" | "B.3mf" | "C.3mf" | "preview.png" | "scene.glb") =>
  `/api/jobs/${encodeURIComponent(jobId)}/${name}`;
