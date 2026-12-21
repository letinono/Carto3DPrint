import { useEffect, useState } from "react";
import { api, ApiError, type CommuneSuggestion } from "../api/client";
import { useStore } from "../store";
import { ImportOsm } from "./ImportOsm";
import { Alert, useDebounced } from "./ui";

export function PlaceSection() {
  const { insee, commune_name } = useStore((s) => s.settings);
  const load = useStore((s) => s.load);
  const info = useStore((s) => s.info);
  const setCommune = useStore((s) => s.setCommune);
  const loadCommune = useStore((s) => s.loadCommune);

  const [query, setQuery] = useState(commune_name);
  const [suggestions, setSuggestions] = useState<CommuneSuggestion[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const debounced = useDebounced(query, 300);

  useEffect(() => setQuery(commune_name), [commune_name]);

  useEffect(() => {
    const q = debounced.trim();
    if (q.length < 2 || q === commune_name) {
      setSuggestions([]);
      return;
    }
    const ctl = new AbortController();
    api
      .communes(q, ctl.signal)
      .then((r) => {
        setSuggestions(r);
        setSearchError(null);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        setSearchError(e instanceof ApiError ? e.message : "Recherche impossible.");
      });
    return () => ctl.abort();
  }, [debounced, commune_name]);

  const pick = (c: CommuneSuggestion) => {
    setCommune(c.insee, c.name);
    setQuery(c.name);
    setSuggestions([]);
    setOpen(false);
  };

  return (
    <div className="stack">
      <label className="field col">
        <span>Commune</span>
        <input
          type="search"
          role="combobox"
          aria-expanded={open && suggestions.length > 0}
          placeholder="Nom de la commune…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
        />
      </label>
      {open && suggestions.length > 0 && (
        <ul className="suggestions" role="listbox">
          {suggestions.map((c) => (
            <li key={c.insee} role="option" aria-selected={c.insee === insee}>
              <button type="button" onClick={() => pick(c)}>
                <strong>{c.name}</strong> {c.postcode ?? ""}
                <small> {c.context ?? ""} · INSEE {c.insee}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
      {searchError && <Alert>{searchError}</Alert>}
      {insee && (
        <p className="hint">
          Commune sélectionnée : <strong>{commune_name}</strong> (INSEE {insee})
        </p>
      )}
      <button
        type="button"
        className="primary"
        disabled={!insee || load.status === "loading"}
        onClick={() => void loadCommune(false)}
      >
        {load.status === "loading" ? "Chargement des données…" : "Charger les données OSM"}
      </button>
      {load.status === "loading" && (
        <Alert kind="info">
          Chargement en cours : le premier chargement d'une commune peut prendre une à deux minutes (plus si les serveurs Overpass sont saturés).
        </Alert>
      )}
      {load.status === "error" && <Alert>{load.error}</Alert>}
      {info && load.status === "done" && info.warning && <Alert kind="warn">{info.warning}</Alert>}
      {info && load.status === "done" && (
        <p className="hint">
          {info.layers.length} couches détectées · emprise {Math.round(info.width_m)} × {Math.round(info.height_m)} m
          {info.from_cache ? " (depuis le cache)" : ""}.{" "}
          <button type="button" className="link" onClick={() => void loadCommune(true)}>
            Recharger depuis OSM
          </button>
        </p>
      )}
      <ImportOsm />
    </div>
  );
}
