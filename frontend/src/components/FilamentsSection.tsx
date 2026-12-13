import { useEffect } from "react";
import { api } from "../api/client";
import { filesOverLimit, nextFilamentCode, overLimitMessage } from "../lib/filaments";
import { FALLBACK_FILAMENTS } from "../lib/defaults";
import { useStore } from "../store";
import { Alert } from "./ui";

/** Charge les filaments par défaut au démarrage (repli local si l'API échoue). */
export function useLoadFilamentDefaults() {
  const setFilamentDefaults = useStore((s) => s.setFilamentDefaults);
  useEffect(() => {
    let cancelled = false;
    api
      .filamentDefaults()
      .then((f) => {
        if (!cancelled && f.length) setFilamentDefaults(f);
      })
      .catch(() => {
        if (!cancelled) setFilamentDefaults(FALLBACK_FILAMENTS);
      });
    return () => {
      cancelled = true;
    };
  }, [setFilamentDefaults]);
}

export function FilamentsSection() {
  const filaments = useStore((s) => s.settings.filaments);
  const result = useStore((s) => s.generation.result);
  const update = useStore((s) => s.updateFilament);
  const add = useStore((s) => s.addFilament);
  const remove = useStore((s) => s.removeFilament);
  const over = filesOverLimit(result?.files ?? []);

  return (
    <div className="stack">
      {over.map((f) => (
        <Alert key={f.file} kind="warn">
          {overLimitMessage(f)}
        </Alert>
      ))}
      <table className="filaments">
        <thead>
          <tr>
            <th>Code</th>
            <th>Nom</th>
            <th>Couleur</th>
            <th>Type</th>
            <th>Densité</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {filaments.map((f, i) => (
            <tr key={i}>
              <td>
                <input
                  aria-label={`Code du filament ${i + 1}`}
                  value={f.code}
                  onChange={(e) => update(f.code, { code: e.target.value })}
                />
              </td>
              <td>
                <input
                  aria-label={`Nom du filament ${f.code}`}
                  value={f.name}
                  onChange={(e) => update(f.code, { name: e.target.value })}
                />
              </td>
              <td>
                <input
                  type="color"
                  aria-label={`Couleur du filament ${f.code}`}
                  value={/^#[0-9a-f]{6}$/i.test(f.color) ? f.color : "#000000"}
                  onChange={(e) => update(f.code, { color: e.target.value.toUpperCase() })}
                />
              </td>
              <td>
                <select
                  aria-label={`Type du filament ${f.code}`}
                  value={f.type}
                  onChange={(e) => {
                    const type = e.target.value as "PLA" | "PETG";
                    update(f.code, { type, density: type === "PETG" ? 1.27 : 1.24 });
                  }}
                >
                  <option>PLA</option>
                  <option>PETG</option>
                </select>
              </td>
              <td>
                <input
                  type="number"
                  step={0.01}
                  min={0.5}
                  aria-label={`Densité du filament ${f.code}`}
                  value={f.density}
                  onChange={(e) => {
                    const d = parseFloat(e.target.value);
                    if (Number.isFinite(d) && d > 0) update(f.code, { density: d });
                  }}
                />
              </td>
              <td>
                <button
                  type="button"
                  aria-label={`Supprimer le filament ${f.code}`}
                  disabled={filaments.length <= 1}
                  onClick={() => remove(f.code)}
                >
                  ✕
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button
        type="button"
        onClick={() =>
          add({
            code: nextFilamentCode(filaments.map((f) => f.code)),
            name: "Nouveau",
            color: "#808080",
            type: "PLA",
            density: 1.24,
          })
        }
      >
        Ajouter un filament
      </button>
    </div>
  );
}
