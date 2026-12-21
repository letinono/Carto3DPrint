import { beforeEach, describe, expect, it } from "vitest";
import { initialState, useStore } from "../store";
import { installMockFetch } from "./mockFetch";

const reset = () => useStore.setState(initialState());

describe("store", () => {
  beforeEach(() => {
    reset();
    installMockFetch();
  });

  it("charge une commune et initialise les couches triées par priorité", async () => {
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().loadCommune();
    const s = useStore.getState();
    expect(s.load.status).toBe("done");
    expect(s.info?.layers).toHaveLength(5);
    expect(s.settings.layers.map((l) => l.id)).toEqual(["buildings", "roads_main", "roads_minor", "water", "parks"]);
    expect(s.settings.layers.find((l) => l.id === "parks")?.filament).toBe("30503");
  });

  it("expose une erreur claire quand le chargement échoue", async () => {
    useStore.getState().setCommune("00000", "Nulle part");
    await useStore.getState().loadCommune();
    const s = useStore.getState();
    expect(s.load.status).toBe("error");
    expect(s.load.error).toContain("Overpass");
  });

  it("importe un fichier OSM et signale un fichier refusé", async () => {
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().importCommune(new Blob(["{}"]));
    expect(useStore.getState().load.status).toBe("done");
    expect(useStore.getState().settings.layers).toHaveLength(5);
    useStore.getState().setCommune("00000", "Nulle part");
    await useStore.getState().importCommune(new Blob(["{}"]));
    expect(useStore.getState().load.error).toContain("INSEE 00000");
  });

  it("signale un serveur injoignable", async () => {
    const fn = installMockFetch();
    fn.mockRejectedValue(new TypeError("fetch failed"));
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().loadCommune();
    expect(useStore.getState().load.error).toMatch(/joindre le serveur/);
  });

  it("réordonne les priorités par glisser-déposer dans un groupe", async () => {
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().loadCommune();
    useStore.getState().moveLayer("roads", "roads_minor", "roads_main");
    const p = Object.fromEntries(useStore.getState().settings.layers.map((l) => [l.id, l.priority]));
    expect(p.roads_minor!).toBeGreaterThan(p.roads_main!);
    // Un déplacement entre groupes est refusé.
    const before = useStore.getState().settings.layers;
    useStore.getState().moveLayer("water", "roads_minor", "water");
    expect(useStore.getState().settings.layers).toBe(before);
  });

  it("impose une largeur minimale de 0,4 mm", async () => {
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().loadCommune();
    useStore.getState().updateLayer("roads_minor", { width_mm: 0.05 });
    expect(useStore.getState().settings.layers.find((l) => l.id === "roads_minor")?.width_mm).toBe(0.4);
  });

  it("sélectionne et désélectionne un bâtiment", () => {
    useStore.getState().selectBuilding("way/12");
    expect(useStore.getState().settings.highlight.osm_id).toBe("way/12");
    useStore.getState().selectBuilding(null);
    expect(useStore.getState().settings.highlight.osm_id).toBeNull();
  });

  it("répercute la suppression/renommage d'un filament sur les références", () => {
    const st = useStore.getState();
    st.updateFilament("10401", { code: "NOIR" });
    expect(useStore.getState().settings.frame.filament).toBe("NOIR");
    useStore.getState().removeFilament("NOIR");
    const s = useStore.getState().settings;
    expect(s.filaments.some((f) => f.code === "NOIR")).toBe(false);
    expect(s.frame.filament).toBe(s.filaments[0]?.code);
  });

  it("génère et bascule sur l'onglet 3D", async () => {
    useStore.getState().setCommune("93055", "Pantin");
    await useStore.getState().loadCommune();
    await useStore.getState().generate();
    const s = useStore.getState();
    expect(s.generation.status).toBe("done");
    expect(s.generation.result?.files.length).toBeGreaterThan(0);
    expect(s.tab).toBe("3d");
  });
});
