import { describe, expect, it } from "vitest";
import type { FileSummary } from "../api/client";
import { filesOverLimit, nextFilamentCode, overLimitMessage } from "../lib/filaments";

const f = (file: "A" | "B" | "C", n: number, flag = n > 4): FileSummary => ({
  file, label: "x", filaments: Array.from({ length: n }, (_, i) => `c${i}`), n_filaments: n, over_ams_limit: flag,
});

describe("détection > 4 filaments", () => {
  it("signale uniquement les fichiers au-dessus de 4", () => {
    expect(filesOverLimit([f("A", 1), f("B", 4), f("C", 5)]).map((x) => x.file)).toEqual(["C"]);
  });
  it("se fie aussi aux comptes si le drapeau serveur est absent", () => {
    expect(filesOverLimit([f("B", 6, false)])).toHaveLength(1);
  });
  it("produit un message en français", () => {
    expect(overLimitMessage(f("B", 5))).toContain("5 filaments");
  });
  it("génère un code de filament libre", () => {
    expect(nextFilamentCode(["F1", "F2"])).toBe("F3");
  });
});
