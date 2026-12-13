import { describe, expect, it } from "vitest";
import { findBuildingAt, lonLatToMm, pointInGeometry } from "../lib/geo";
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
});
