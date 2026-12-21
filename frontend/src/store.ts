import { create } from "zustand";
import {
  api,
  ApiError,
  type CommuneInfo,
  type Filament,
  type GenerateResponse,
  type HighlightSettings,
  type LayerSetting,
  type MapSettings,
  type Preview2D,
  type FrameSettings,
  type RoseSettings,
  type Settings,
} from "./api/client";
import { defaultSettings, layersFromCommune, MIN_LINE_WIDTH_MM } from "./lib/defaults";
import { groupLayerIds, reorderPriorities } from "./lib/layers";
import { toApiSettings } from "./lib/preset";

export type Status = "idle" | "loading" | "error" | "done";

export interface AppState {
  settings: Settings;
  info: CommuneInfo | null;
  load: { status: Status; error: string | null };
  generation: { status: Status; error: string | null; result: GenerateResponse | null };
  /** Réglages utilisés pour la dernière génération (l'aperçu 3D est périmé s'ils ont changé). */
  generatedFor: Settings | null;
  tab: "map" | "3d";
  /** Dernier aperçu 2D reçu (sert à retrouver un bâtiment depuis une adresse). */
  preview: Preview2D | null;
  /** Point (mm) sur lequel la carte doit se centrer. */
  focus: [number, number] | null;

  setTab: (t: "map" | "3d") => void;
  setPreview: (p: Preview2D | null) => void;
  setFocus: (p: [number, number] | null) => void;
  setFilamentDefaults: (f: Filament[]) => void;
  setCommune: (insee: string, name: string) => void;
  loadCommune: (force?: boolean) => Promise<void>;
  /** Importe un fichier JSON Overpass pour la commune sélectionnée. */
  importCommune: (file: Blob) => Promise<void>;
  setHighlight: (patch: Partial<HighlightSettings>) => void;
  selectBuilding: (osmId: string | null) => void;
  updateLayer: (id: string, patch: Partial<LayerSetting>) => void;
  moveLayer: (groupId: string, activeId: string, overId: string) => void;
  setMap: (patch: Partial<MapSettings>) => void;
  setFrame: (patch: Partial<FrameSettings>) => void;
  setRose: (patch: Partial<RoseSettings>) => void;
  setFilaments: (f: Filament[]) => void;
  updateFilament: (code: string, patch: Partial<Filament>) => void;
  addFilament: (f: Filament) => void;
  removeFilament: (code: string) => void;
  applyPreset: (s: Settings) => void;
  generate: () => Promise<void>;
  apiSettings: () => Settings;
}

export const initialState = () => ({
  settings: defaultSettings(),
  info: null as CommuneInfo | null,
  load: { status: "idle" as Status, error: null as string | null },
  generation: {
    status: "idle" as Status,
    error: null as string | null,
    result: null as GenerateResponse | null,
  },
  generatedFor: null as Settings | null,
  tab: "map" as const,
  preview: null as Preview2D | null,
  focus: null as [number, number] | null,
});

const errText = (e: unknown) =>
  e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Erreur inconnue.";

/** Charge les infos d'une commune (Overpass ou import) et met à jour couches et état. */
async function applyInfo(insee: string, fetchInfo: () => Promise<CommuneInfo>) {
  useStore.setState({ load: { status: "loading", error: null } });
  try {
    const info = await fetchInfo();
    if (useStore.getState().settings.insee !== insee) return; // commune changée entre-temps
    useStore.setState((s) => {
      const known = new Map(s.settings.layers.map((l) => [l.id, l]));
      const fresh = layersFromCommune(info, s.settings.filaments);
      // Conserve les réglages existants (préréglage rechargé) pour les couches connues.
      const layers = fresh.map((l) => known.get(l.id) ?? l);
      return {
        info,
        load: { status: "done", error: null },
        settings: { ...s.settings, commune_name: info.name, layers },
      };
    });
  } catch (e) {
    useStore.setState({ load: { status: "error", error: errText(e) } });
  }
}

export const useStore = create<AppState>((set, get) => ({
  ...initialState(),

  setTab: (tab) => set({ tab }),
  setPreview: (preview) => set({ preview }),
  setFocus: (focus) => set({ focus }),

  setFilamentDefaults: (filaments) =>
    set((s) => ({ settings: { ...s.settings, filaments: filaments.map((f) => ({ ...f })) } })),

  setCommune: (insee, name) =>
    set((s) => ({
      settings: { ...s.settings, insee, commune_name: name, layers: [] },
      info: null,
      preview: null,
      focus: null,
      load: { status: "idle", error: null },
      generation: { status: "idle", error: null, result: null },
      generatedFor: null,
    })),

  loadCommune: async (force = false) => {
    const { insee } = get().settings;
    if (!insee) return;
    await applyInfo(insee, () => api.load(insee, force));
  },

  importCommune: async (file) => {
    const { insee } = get().settings;
    if (!insee) return;
    await applyInfo(insee, () => api.importFile(insee, file));
  },

  setHighlight: (patch) =>
    set((s) => ({ settings: { ...s.settings, highlight: { ...s.settings.highlight, ...patch } } })),

  selectBuilding: (osmId) =>
    set((s) => ({
      settings: {
        ...s.settings,
        highlight: {
          ...s.settings.highlight,
          osm_id: osmId,
          address: osmId === s.settings.highlight.osm_id ? s.settings.highlight.address : null,
        },
      },
    })),

  updateLayer: (id, patch) =>
    set((s) => ({
      settings: {
        ...s.settings,
        layers: s.settings.layers.map((l) => {
          if (l.id !== id) return l;
          const next = { ...l, ...patch };
          if (next.width_mm != null) next.width_mm = Math.max(MIN_LINE_WIDTH_MM, next.width_mm);
          return next;
        }),
      },
    })),

  moveLayer: (groupId, activeId, overId) =>
    set((s) => {
      const infos = s.info?.layers ?? [];
      const group = infos.find((i) => i.id === activeId)?.group;
      if (!group || groupId !== group) return {};
      const ids = groupLayerIds(s.settings.layers, infos, group);
      return {
        settings: {
          ...s.settings,
          layers: reorderPriorities(s.settings.layers, ids, activeId, overId),
        },
      };
    }),

  setMap: (patch) => set((s) => ({ settings: { ...s.settings, map: { ...s.settings.map, ...patch } } })),
  setFrame: (patch) =>
    set((s) => ({ settings: { ...s.settings, frame: { ...s.settings.frame, ...patch } } })),
  setRose: (patch) =>
    set((s) => ({ settings: { ...s.settings, rose: { ...s.settings.rose, ...patch } } })),

  setFilaments: (filaments) => set((s) => ({ settings: { ...s.settings, filaments } })),
  updateFilament: (code, patch) =>
    set((s) => ({
      settings: {
        ...s.settings,
        filaments: s.settings.filaments.map((f) => (f.code === code ? { ...f, ...patch } : f)),
        // Si le code change, les références suivent.
        ...(patch.code && patch.code !== code ? renameRefs(s.settings, code, patch.code) : {}),
      },
    })),
  addFilament: (f) => set((s) => ({ settings: { ...s.settings, filaments: [...s.settings.filaments, f] } })),
  removeFilament: (code) =>
    set((s) => {
      const rest = s.settings.filaments.filter((f) => f.code !== code);
      const fallback = rest[0]?.code ?? "";
      const fix = (c: string) => (c === code ? fallback : c);
      const st = s.settings;
      return {
        settings: {
          ...st,
          filaments: rest,
          layers: st.layers.map((l) => ({ ...l, filament: fix(l.filament) })),
          highlight: { ...st.highlight, filament: fix(st.highlight.filament) },
          map: {
            ...st.map,
            ground_filament: fix(st.map.ground_filament),
            building_filament: fix(st.map.building_filament),
          },
          frame: { ...st.frame, filament: fix(st.frame.filament) },
          rose: { ...st.rose, filament: fix(st.rose.filament) },
        },
      };
    }),

  applyPreset: (settings) =>
    set({
      settings,
      info: null,
      preview: null,
      focus: null,
      load: { status: "idle", error: null },
      generation: { status: "idle", error: null, result: null },
      generatedFor: null,
    }),

  apiSettings: () => toApiSettings(get().settings),

  generate: async () => {
    set({ generation: { status: "loading", error: null, result: null } });
    const settings = get().settings;
    try {
      const result = await api.generate(get().apiSettings());
      set({ generation: { status: "done", error: null, result }, generatedFor: settings, tab: "3d" });
    } catch (e) {
      set({ generation: { status: "error", error: errText(e), result: null } });
    }
  },
}));

function renameRefs(st: Settings, from: string, to: string): Partial<Settings> {
  const fix = (c: string) => (c === from ? to : c);
  return {
    layers: st.layers.map((l) => ({ ...l, filament: fix(l.filament) })),
    highlight: { ...st.highlight, filament: fix(st.highlight.filament) },
    map: {
      ...st.map,
      ground_filament: fix(st.map.ground_filament),
      building_filament: fix(st.map.building_filament),
    },
    frame: { ...st.frame, filament: fix(st.frame.filament) },
    rose: { ...st.rose, filament: fix(st.rose.filament) },
  };
}


