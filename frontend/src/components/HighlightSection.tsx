import { useEffect, useState } from "react";
import { api, ApiError, type AddressHit } from "../api/client";
import { addressToMm, pickBuilding, STALE_SERVER_MSG } from "../lib/geo";
import { useStore } from "../store";
import { Alert, FilamentSelect, NumberField, useDebounced } from "./ui";

export function HighlightSection() {
  const settings = useStore((s) => s.settings);
  const info = useStore((s) => s.info);
  const preview = useStore((s) => s.preview);
  const setHighlight = useStore((s) => s.setHighlight);
  const selectBuilding = useStore((s) => s.selectBuilding);
  const setFocus = useStore((s) => s.setFocus);
  const h = settings.highlight;

  const [query, setQuery] = useState(h.address ?? "");
  const [hits, setHits] = useState<AddressHit[]>([]);
  const [msg, setMsg] = useState<{ kind: "error" | "warn"; text: string } | null>(null);
  const debounced = useDebounced(query, 350);

  useEffect(() => {
    const q = debounced.trim();
    if (q.length < 4 || q === h.address) {
      setHits([]);
      return;
    }
    const ctl = new AbortController();
    api
      .addresses(q, settings.insee || undefined, ctl.signal)
      .then((r) => {
        setHits(r);
        setMsg(null);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        setMsg({ kind: "error", text: e instanceof ApiError ? e.message : "Recherche d'adresse impossible." });
      });
    return () => ctl.abort();
  }, [debounced, settings.insee, h.address]);

  const pick = async (hit: AddressHit) => {
    setHits([]);
    setQuery(hit.label);
    if (!info || !preview) {
      setHighlight({ address: hit.label });
      setMsg({ kind: "warn", text: "Chargez d'abord la commune pour associer l'adresse à un bâtiment." });
      return;
    }
    const [x, y] = addressToMm(hit, info, preview);
    setFocus([x, y]);
    // Point d'adresse : souvent sur la façade ou dans la rue, d'où la tolérance de 30 m.
    if (hit.x_l93 == null || hit.y_l93 == null) {
      setMsg({ kind: "error", text: STALE_SERVER_MSG });
      return;
    }
    let id: string | null;
    try {
      id = await pickBuilding(settings.insee, preview, x, y, 30);
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof ApiError ? e.message : "Recherche du bâtiment impossible." });
      return;
    }
    if (id) {
      setHighlight({ osm_id: id, address: hit.label });
      setMsg(null);
    } else {
      setHighlight({ address: hit.label });
      setMsg({
        kind: "warn",
        text: "Aucun bâtiment trouvé à cette adresse : cliquez sur le bâtiment dans la carte 2D.",
      });
    }
  };

  return (
    <div className="stack">
      <label className="field col">
        <span>Adresse</span>
        <input
          type="search"
          placeholder="Ex. 1 place de la Mairie…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </label>
      {hits.length > 0 && (
        <ul className="suggestions" role="listbox">
          {hits.map((a) => (
            <li key={`${a.label}-${a.lon}`} role="option" aria-selected={false}>
              <button type="button" onClick={() => void pick(a)}>
                {a.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <p className="hint">Ou cliquez sur un bâtiment dans la carte 2D.</p>
      <div className="row">
        <span>
          {h.osm_id ? (
            <>
              Bâtiment : <code>{h.osm_id}</code>
            </>
          ) : (
            "Aucun bâtiment mis en avant"
          )}
        </span>
        <button
          type="button"
          disabled={!h.osm_id}
          onClick={() => {
            selectBuilding(null);
            setQuery("");
            setMsg(null);
          }}
        >
          Aucun
        </button>
      </div>
      <FilamentSelect
        label="Couleur (filament)"
        value={h.filament}
        filaments={settings.filaments}
        onChange={(filament) => setHighlight({ filament })}
      />
      <NumberField
        label="Hauteur au-dessus des voisins"
        value={h.extra_height_mm}
        min={0}
        step={0.5}
        unit="mm"
        onChange={(extra_height_mm) => setHighlight({ extra_height_mm })}
      />
      <p className="hint">Au-dessus du plus haut bâtiment voisin (à moins de 1 cm sur la carte). L'emprise du bâtiment reste identique.</p>
    </div>
  );
}
