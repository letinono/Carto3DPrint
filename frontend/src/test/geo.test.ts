import { describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import { addressToMm, findBuildingAt, HIGHLIGHT_LAYER_ID, lonLatToMm, pickBuilding, pointInGeometry, STALE_SERVER_MSG } from "../lib/geo";
import { MOCK_INFO, mockPreview } from "../../mocks/fixtures";
import { defaultSettings } from "../lib/defaults";

describe("géométrie", () => {
  it("projette le centre à l'origine et le nord vers +Y", () => {
    expect(lonLatToMm([2.4, 48.894], [2.4, 48.894], 0.15)).toEqual([0, 0]);
    const [x, y] = lonLatToMm([2.4, 48.895], [2.4, 48.894], 0.15);
    expect(x).toBeCloseTo(0);
    expect(y).toBeGreaterThan(0);
  });

  it("teste l'appartenance avec trous", () => {
    const g = { type: "Polygon", coordinates: [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]] };
    expect(pointInGeometry(1, 1, g)).toBe(true);
    expect(pointInGeometry(5, 5, g)).toBe(false);
    expect(pointInGeometry(11, 1, g)).toBe(false);
  });

  it("retrouve le bâtiment sous un point", () => {
    const s = defaultSettings();
    s.layers = MOCK_INFO.layers.map((l) => ({ id: l.id, enabled: true, filament: "10102", mode: "flush", depth_mm: 0.6, height_mm: 0.4, width_mm: null, priority: l.default_priority }));
    const p = mockPreview(s);
    expect(findBuildingAt(p, MOCK_INFO, -63, -43)).toBe("way/100");
    expect(findBuildingAt(p, MOCK_INFO, 500, 500)).toBeNull();
  });

  it("retrouve aussi le bâtiment déjà mis en avant", () => {
    const p = mockPreview(defaultSettings());
    const sq = { type: "Polygon", coordinates: [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]] };
    p.layers = [{ id: HIGHLIGHT_LAYER_ID, features: [{ type: "Feature", geometry: sq, properties: { osm_id: "way/7" } }] }];
    expect(findBuildingAt(p, MOCK_INFO, 2, 2)).toBe("way/7");
  });

  it("place une adresse via Lambert 93 quand elle est fournie", () => {
    const p = { ...mockPreview(defaultSettings()), scale_mm_per_m: 0.2, origin_l93: [652000, 6862000] as [number, number] };
    const hit = { label: "x", lon: 0, lat: 0, x_l93: 652100, y_l93: 6861950 };
    expect(addressToMm(hit, MOCK_INFO, p)).toEqual([20, -10]);
    // sans L93 : repli sur l'approximation lon/lat
    const [x, y] = addressToMm({ label: "x", lon: 2.4, lat: 48.894 }, MOCK_INFO, p);
    expect(x).toBeCloseTo(0);
    expect(y).toBeCloseTo(0);
  });

  it("demande le bâtiment au serveur en Lambert 93, et signale un serveur pas à jour", async () => {
    const p = { ...mockPreview(defaultSettings()), scale_mm_per_m: 0.2, origin_l93: [652000, 6862000] as [number, number] };
    const spy = vi.spyOn(api, "buildingAt").mockResolvedValueOnce({ osm_id: "way/9", distance_m: 0 });
    expect(await pickBuilding("93055", p, 20, -10, 30)).toBe("way/9");
    expect(spy).toHaveBeenCalledWith("93055", 652100, 6861950, 30);
    // ancien serveur sans la route : message explicite, pas de repli silencieux faux
    spy.mockRejectedValueOnce(new ApiError("Not Found", 404));
    await expect(pickBuilding("93055", p, 500, 500, 30)).rejects.toThrow(STALE_SERVER_MSG);
    await expect(pickBuilding("93055", { ...p, origin_l93: null }, 0, 0, 30)).rejects.toThrow(STALE_SERVER_MSG);
    spy.mockRestore();
  });
});
