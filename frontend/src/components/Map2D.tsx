import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, useMap } from "react-leaflet";
import { api, ApiError, type Preview2D } from "../api/client";
import { geometryBounds, HIGHLIGHT_LAYER_ID, pickBuilding } from "../lib/geo";
import { useStore } from "../store";
import { Alert, Attribution, useDebounced } from "./ui";

type Geom = { type?: unknown; coordinates?: unknown };

/** mm (x est, y nord) -> LatLng de CRS.Simple (lat = y, lng = x : le nord est en haut, sans inversion). */
const toLatLng = (c: number[]) => L.latLng(c[1] as number, c[0] as number);

function geomLatLngs(g: Geom) {
  const deep = g.type === "MultiPolygon" ? 2 : 1;
  return L.GeoJSON.coordsToLatLngs(g.coordinates as never, deep, toLatLng);
}

function shift(ll: unknown, dx: number, dy: number): unknown {
  if (Array.isArray(ll)) return ll.map((x) => shift(x, dx, dy));
  const p = ll as L.LatLng;
  return L.latLng(p.lat + dy, p.lng + dx);
}

/** Dessine l'aperçu : couches colorées, limite, cadre, zone de la rose (déplaçable en mode manuel). */
function PreviewOverlay({ preview, onPickError }: { preview: Preview2D; onPickError: (m: string | null) => void }) {
  const map = useMap();
  const settings = useStore((s) => s.settings);
  const info = useStore((s) => s.info);
  const selectBuilding = useStore((s) => s.selectBuilding);
  const setRose = useStore((s) => s.setRose);
  const focus = useStore((s) => s.focus);
  const fitted = useRef<string | null>(null);
  const draggedAt = useRef(0);

  const colorOf = useMemo(() => {
    const byFil = new Map(settings.filaments.map((f) => [f.code, f.color]));
    return (layerId: string) => {
      const l = settings.layers.find((x) => x.id === layerId);
      return (l && byFil.get(l.filament)) || "#999999";
    };
  }, [settings.filaments, settings.layers]);

  const highlightColor = settings.filaments.find((f) => f.code === settings.highlight.filament)?.color ?? "#C12E1F";
  const selected = settings.highlight.osm_id;
  const manual = settings.rose.enabled && settings.rose.placement === "manual";

  useEffect(() => {
    const group = L.layerGroup().addTo(map);

    L.geoJSON(preview.boundary as unknown as GeoJSON.GeoJsonObject, {
      coordsToLatLng: toLatLng,
      interactive: false,
      style: { color: "#444", weight: 1, fill: true, fillColor: "#f4f1ea", fillOpacity: 1 },
    }).addTo(group);

    const buildingIds = new Set(info?.layers.filter((l) => l.group === "buildings").map((l) => l.id));
    for (const layer of preview.layers) {
      const color = colorOf(layer.id);
      // Le bâtiment mis en avant est renvoyé dans sa propre couche : il reste cliquable.
      const isHighlight = layer.id === HIGHLIGHT_LAYER_ID;
      const isBuilding = isHighlight || buildingIds.has(layer.id);
      L.geoJSON(layer.features as unknown as GeoJSON.GeoJsonObject[] as never, {
        coordsToLatLng: toLatLng,
        interactive: false,
        style: (f) => {
          const sel = isHighlight || (isBuilding && selected != null && f?.properties?.osm_id === selected);
          return sel
            ? { color: "#ff2bd6", weight: 3, fillColor: highlightColor, fillOpacity: 1 }
            : { color: color, weight: 0.4, fillColor: color, fillOpacity: 1 };
        },
      }).addTo(group);
    }

    if (preview.frame_outline) {
      L.geoJSON(preview.frame_outline as unknown as GeoJSON.GeoJsonObject, {
        coordsToLatLng: toLatLng,
          interactive: false,
        style: { color: "#111", weight: 2, fill: false, dashArray: "6 4" },
      }).addTo(group);
    }

    if (preview.rose_box) {
      const rb = preview.rose_box as Geom;
      // En manuel, la zone est dessinée à la position demandée sans attendre le nouvel aperçu.
      const center = preview.rose_center ?? [0, 0];
      const target = manual ? (settings.rose.manual_xy_mm ?? center) : center;
      const base = shift(geomLatLngs(rb), target[0] - center[0], target[1] - center[1]);
      const poly = L.polygon(base as never, {
          color: "#1d6fd8",
        weight: 2,
        fillColor: "#1d6fd8",
        fillOpacity: 0.18,
        // Toujours déplaçable : la glisser passe la rose en placement manuel.
        interactive: true,
      }).addTo(group);
      poly.on("click", (e: L.LeafletMouseEvent) => L.DomEvent.stopPropagation(e));
      poly.on("mouseover", () => map.getContainer().style.setProperty("cursor", "move"));
      poly.on("mouseout", () => map.getContainer().style.removeProperty("cursor"));
      poly.on("mousedown", (e: L.LeafletMouseEvent) => {
        L.DomEvent.stop(e);
        map.dragging.disable();
        const start = e.latlng;
        let last = start;
        const move = (ev: L.LeafletMouseEvent) => {
          last = ev.latlng;
          poly.setLatLngs(shift(base, last.lng - start.lng, last.lat - start.lat) as never);
        };
        // Relâché n'importe où (même hors de la carte) : on termine le déplacement.
        const up = () => {
          map.off("mousemove", move);
          document.removeEventListener("mouseup", up);
          map.dragging.enable();
          if (last === start) return;
          draggedAt.current = Date.now();
          const c = target;
          setRose({
            placement: "manual",
            manual_xy_mm: [
              Math.round((c[0] + last.lng - start.lng) * 100) / 100,
              Math.round((c[1] + last.lat - start.lat) * 100) / 100,
            ],
          });
        };
        map.on("mousemove", move);
        document.addEventListener("mouseup", up);
      });
    }
    // Clic : bâtiment le plus proche selon les contours OSM réels (tolérance ~6 px à l'écran).
    const onClick = (e: L.LeafletMouseEvent) => {
      if (!info || Date.now() - draggedAt.current < 400) return; // fin d'un glisser de la rose
      const tolMm = 6 / 2 ** map.getZoom();
      const maxDist = Math.min(2000, Math.max(3, tolMm / preview.scale_mm_per_m));
      pickBuilding(settings.insee, preview, e.latlng.lng, e.latlng.lat, maxDist).then(
        (id) => {
          onPickError(null);
          if (id) selectBuilding(id === selected ? null : id);
        },
        (err: unknown) => onPickError(err instanceof ApiError ? err.message : "Recherche du bâtiment impossible."),
      );
    };
    map.on("click", onClick);
    return () => {
      map.off("click", onClick);
      group.remove();
    };
  }, [map, preview, colorOf, selected, highlightColor, info, manual, selectBuilding, setRose, settings.rose.manual_xy_mm, settings.insee, onPickError]);

  // Cadrage initial par commune.
  useEffect(() => {
    if (fitted.current === settings.insee) return;
    const b = geometryBounds(preview.boundary as Geom);
    if (!b) return;
    fitted.current = settings.insee;
    map.fitBounds([
      [b[1], b[0]],
      [b[3], b[2]],
    ]);
  }, [map, preview, settings.insee]);

  useEffect(() => {
    if (focus) map.setView([focus[1], focus[0]], Math.max(map.getZoom(), 2));
  }, [map, focus]);

  return null;
}

/** Récupère l'aperçu 2D (debounce) à chaque changement de réglages. */
function usePreviewFetch() {
  const settings = useStore((s) => s.settings);
  const info = useStore((s) => s.info);
  const apiSettings = useStore((s) => s.apiSettings);
  const setPreview = useStore((s) => s.setPreview);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useDebounced(info ? JSON.stringify(settings) : "", 450);

  useEffect(() => {
    if (!key) return;
    const ctl = new AbortController();
    setBusy(true);
    api
      .preview2d(apiSettings(), ctl.signal)
      .then((p) => {
        setPreview(p);
        setError(null);
        setBusy(false);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : "Aperçu 2D indisponible.");
        setBusy(false);
      });
    return () => ctl.abort();
  }, [key, apiSettings, setPreview]);

  return { error, busy };
}

export function Map2D() {
  const info = useStore((s) => s.info);
  const preview = useStore((s) => s.preview);
  const { error, busy } = usePreviewFetch();
  const [pickError, setPickError] = useState<string | null>(null);

  return (
    <div className="map2d">
      <MapContainer
        crs={L.CRS.Simple}
        center={[0, 0]}
        zoom={1}
        minZoom={-4}
        maxZoom={6}
        zoomSnap={0.25}
        zoomControl
        attributionControl={false}
        preferCanvas
        style={{ height: "100%", width: "100%", background: "#e8e6e1" }}
      >
        {preview && <PreviewOverlay preview={preview} onPickError={setPickError} />}
      </MapContainer>
      <div className="map-overlay">
        {!info && <Alert kind="info">Choisissez une commune et chargez ses données pour afficher la carte.</Alert>}
        {busy && <span className="badge">Mise à jour…</span>}
        {error && <Alert>{error}</Alert>}
        {pickError && <Alert>{pickError}</Alert>}
        {preview?.warnings.map((w) => (
          <Alert key={w} kind="warn">
            {w}
          </Alert>
        ))}
      </div>
      <Attribution />
    </div>
  );
}
