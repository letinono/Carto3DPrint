import { describe, expect, it } from "vitest";
import type { LayerInfo, LayerSetting } from "../api/client";
import { applyOrder, groupLayerIds, reorderPriorities } from "../lib/layers";
import { layerSettingFromInfo, nearestFilament, FALLBACK_FILAMENTS } from "../lib/defaults";
import { MOCK_INFO } from "../../mocks/fixtures";

const mk = (id: string, priority: number): LayerSetting => ({
  id, enabled: true, filament: "10102", mode: "flush", depth_mm: 0.6, height_mm: 0.4, width_mm: null, priority,
});

describe("priorités de couches", () => {
  const infos = MOCK_INFO.layers;
  const layers = [mk("buildings", 50), mk("roads_main", 30), mk("roads_minor", 25), mk("water", 10), mk("parks", 5)];

  it("liste un groupe du plus prioritaire au moins", () => {
    expect(groupLayerIds(layers, infos, "roads")).toEqual(["roads_main", "roads_minor"]);
  });

  it("réordonne dans un groupe en réutilisant les priorités du groupe", () => {
    const out = reorderPriorities(layers, ["roads_main", "roads_minor"], "roads_minor", "roads_main");
    const p = Object.fromEntries(out.map((l) => [l.id, l.priority]));
    expect(p.roads_minor).toBe(30);
    expect(p.roads_main).toBe(25);
    expect(p.buildings).toBe(50);
    expect(p.water).toBe(10);
  });

  it("ne change rien si la position est identique ou inconnue", () => {
    expect(reorderPriorities(layers, ["roads_main", "roads_minor"], "roads_main", "roads_main")).toBe(layers);
    expect(reorderPriorities(layers, ["roads_main", "roads_minor"], "x", "roads_main")).toBe(layers);
  });

  it("rend les priorités strictes si elles étaient égales", () => {
    const tied = [mk("a", 5), mk("b", 5), mk("c", 5)];
    const out = applyOrder(tied, ["c", "b", "a"]);
    const p = out.map((l) => l.priority);
    expect(new Set(p).size).toBe(3);
    expect(out.find((l) => l.id === "c")!.priority).toBeGreaterThan(out.find((l) => l.id === "a")!.priority);
  });
});

describe("valeurs par défaut des couches", () => {
  it("choisit le filament le plus proche de la couleur", () => {
    expect(nearestFilament("#3F8E43", FALLBACK_FILAMENTS)).toBe("30503");
    expect(nearestFilament("#fafafa", FALLBACK_FILAMENTS)).toBe("10102");
  });

  it("impose la largeur minimale 0,4 mm aux lignes", () => {
    const line: LayerInfo = { ...MOCK_INFO.layers[1]!, default_width_mm: 0.1 };
    expect(layerSettingFromInfo(line, FALLBACK_FILAMENTS).width_mm).toBe(0.4);
    expect(layerSettingFromInfo(MOCK_INFO.layers[0]!, FALLBACK_FILAMENTS).width_mm).toBeNull();
  });
});
