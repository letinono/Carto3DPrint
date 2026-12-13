import { jobFileUrl, type GenerateResponse } from "../api/client";
import { filesOverLimit, overLimitMessage } from "../lib/filaments";
import { useStore } from "../store";
import { Alert } from "./ui";

const fmt = (n: number, d = 1) => n.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });

export function QuantitiesTable({ result }: { result: GenerateResponse }) {
  const filaments = useStore((s) => s.settings.filaments);
  const name = (code: string) => filaments.find((f) => f.code === code)?.name ?? code;
  return (
    <table className="quantities">
      <thead>
        <tr>
          <th>Fichier</th>
          <th>Pièce</th>
          <th>Filament</th>
          <th>Volume (cm³)</th>
          <th>Masse (g)</th>
          <th>Longueur (m)</th>
        </tr>
      </thead>
      <tbody>
        {result.quantities.map((q) => (
          <tr key={`${q.file}-${q.part}`}>
            <td>{q.file}</td>
            <td>{q.part}</td>
            <td>{name(q.filament)}</td>
            <td>{fmt(q.volume_mm3 / 1000)}</td>
            <td>{fmt(q.grams)}</td>
            <td>{fmt(q.meters, 2)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <th colSpan={4}>Total</th>
          <th>{fmt(result.total_grams)}</th>
          <th>{fmt(result.total_meters, 2)}</th>
        </tr>
      </tfoot>
    </table>
  );
}

export function Results() {
  const result = useStore((s) => s.generation.result);
  if (!result) return null;
  const over = filesOverLimit(result.files);
  const nonManifold = Object.entries(result.non_manifold_edges).filter(([, n]) => n > 0);
  return (
    <section className="results" aria-label="Résultats de génération">
      <h3>Résultats</h3>
      {result.warnings.map((w) => (
        <Alert key={w} kind="warn">
          {w}
        </Alert>
      ))}
      {nonManifold.length > 0 && (
        <Alert kind="warn">
          Arêtes non manifold détectées : {nonManifold.map(([p, n]) => `${p} (${n})`).join(", ")}.
        </Alert>
      )}
      {over.map((f) => (
        <Alert key={f.file} kind="warn">
          {overLimitMessage(f)}
        </Alert>
      ))}
      <div className="downloads">
        {result.files.map((f) => (
          <a
            key={f.file}
            className="button"
            href={result.files_urls[f.file] ?? jobFileUrl(result.job_id, `${f.file}.3mf`)}
            download={`${f.file}.3mf`}
          >
            Télécharger {f.file}.3mf — {f.label} ({f.n_filaments} filament{f.n_filaments > 1 ? "s" : ""})
          </a>
        ))}
        <a className="button" href={result.png_url} download="preview.png">
          Télécharger l'aperçu PNG
        </a>
      </div>
      <QuantitiesTable result={result} />
      <small className="attrib">{result.attribution} · IGN · Base Adresse Nationale</small>
    </section>
  );
}
