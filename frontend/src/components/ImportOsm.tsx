import { useEffect, useRef, useState } from "react";
import { api, ApiError, type ImportQuery } from "../api/client";
import { useStore } from "../store";
import { Alert } from "./ui";

const hostOf = (url: string) => {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
};

/** Import d'un JSON Overpass téléchargé hors de l'appli (serveurs saturés, poste hors ligne…). */
export function ImportOsm() {
  const insee = useStore((s) => s.settings.insee);
  const load = useStore((s) => s.load);
  const importCommune = useStore((s) => s.importCommune);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState<ImportQuery | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open || !insee) return;
    const ctl = new AbortController();
    setQ(null);
    api
      .importQuery(insee, ctl.signal)
      .then((r) => {
        setQ(r);
        setError(null);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : "Requête d'import indisponible.");
      });
    return () => ctl.abort();
  }, [open, insee]);

  if (!insee) return null;

  return (
    <details className="import-osm" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Importer un fichier OSM (si Overpass ne répond pas)</summary>
      <ol className="hint">
        <li>
          Téléchargez le fichier JSON de la commune, directement :{" "}
          {q?.download_urls.map((u, i) => (
            <span key={u}>
              {i > 0 && " · "}
              <a href={u} target="_blank" rel="noreferrer">
                via {hostOf(u)}
              </a>
            </span>
          )) ?? "…"}
          {q && (
            <>
              {" "}
              ou depuis{" "}
              <a href={q.overpass_turbo_url} target="_blank" rel="noreferrer">
                overpass-turbo
              </a>{" "}
              (Exporter → données brutes directement depuis l'API Overpass).
            </>
          )}{" "}
          Une grande commune peut demander plusieurs minutes.
        </li>
        <li>
          Choisissez le fichier obtenu :{" "}
          <input
            ref={fileRef}
            type="file"
            accept=".json,application/json"
            aria-label="Fichier JSON Overpass"
            disabled={load.status === "loading"}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void importCommune(f).finally(() => fileRef.current && (fileRef.current.value = ""));
            }}
          />
        </li>
      </ol>
      {q && (
        <details>
          <summary className="hint">Voir la requête</summary>
          <textarea readOnly rows={6} value={q.query} aria-label="Requête Overpass" />
        </details>
      )}
      {error && <Alert>{error}</Alert>}
    </details>
  );
}
