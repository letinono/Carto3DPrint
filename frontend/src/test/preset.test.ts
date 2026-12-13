import { describe, expect, it } from "vitest";
import { defaultSettings } from "../lib/defaults";
import { fromPreset, parsePresetText, PresetError, toApiSettings, toPreset } from "../lib/preset";

describe("préréglages", () => {
  it("fait l'aller-retour sans perte", () => {
    const s = defaultSettings();
    s.insee = "93055";
    s.commune_name = "Pantin";
    s.map.relief = true;
    s.rose.placement = "manual";
    s.rose.manual_xy_mm = [12.5, -3];
    s.layers = [{ id: "water", enabled: false, filament: "11603", mode: "recessed", depth_mm: 0.8, height_mm: 0.4, width_mm: null, priority: 3 }];
    const text = JSON.stringify(toPreset(s, new Date("2026-01-01T00:00:00Z")));
    expect(parsePresetText(text)).toEqual(s);
  });

  it("est versionné et identifié", () => {
    const p = toPreset(defaultSettings());
    expect(p.format).toBe("cartogen-preset");
    expect(p.version).toBe(1);
  });

  it("complète les champs manquants avec les valeurs par défaut", () => {
    const s = fromPreset({ insee: "75056", map: { relief: true } });
    expect(s.map.relief).toBe(true);
    expect(s.map.max_size_mm).toBe(200);
    expect(s.frame.enabled).toBe(true);
    expect(s.filaments.length).toBeGreaterThan(0);
  });

  it("ignore les types incorrects et les champs inconnus", () => {
    const s = fromPreset({ insee: "1", map: { max_size_mm: "grand", inconnu: 1 }, layers: [42, { id: "a", filament: "x" }] });
    expect(s.map.max_size_mm).toBe(200);
    expect("inconnu" in s.map).toBe(false);
    expect(s.layers).toHaveLength(1);
  });

  it("refuse les fichiers invalides ou trop récents", () => {
    expect(() => parsePresetText("pas du json")).toThrow(PresetError);
    expect(() => fromPreset({ format: "cartogen-preset", version: 99, settings: { insee: "1" } })).toThrow(/trop récent/);
    expect(() => fromPreset({ a: 1 })).toThrow(PresetError);
    expect(() => fromPreset(null)).toThrow(PresetError);
  });

  it("nettoie les réglages envoyés à l'API", () => {
    const s = defaultSettings();
    s.insee = "1";
    s.rose.text = "   ";
    s.rose.manual_xy_mm = [1, 2];
    s.layers = [{ id: "r", enabled: true, filament: "10102", mode: "flush", depth_mm: 0.6, height_mm: 0.4, width_mm: 0.1, priority: 1 }];
    const out = toApiSettings(s);
    expect(out.rose.text).toBeNull();
    expect(out.rose.manual_xy_mm).toBeNull();
    expect(out.layers[0]!.width_mm).toBe(0.4);
  });
});
