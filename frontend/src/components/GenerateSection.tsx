import { useRef, useState } from "react";
import { filesOverLimit, overLimitMessage } from "../lib/filaments";
import { parsePresetText, PresetError, toPreset } from "../lib/preset";
import { useStore } from "../store";
import { Alert } from "./ui";

export function GenerateSection() {
  const settings = useStore((s) => s.settings);
  const info = useStore((s) => s.info);
  const generation = useStore((s) => s.generation);
  const generate = useStore((s) => s.generate);
  const applyPreset = useStore((s) => s.applyPreset);
  const loadCommune = useStore((s) => s.loadCommune);
  const fileRef = useRef<HTMLInputElement>(null);
  const [presetMsg, setPresetMsg] = useState<{ kind: "error" | "info"; text: string } | null>(null);

  const savePreset = () => {
    const blob = new Blob([JSON.stringify(toPreset(settings), null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `cartogen-${settings.commune_name || settings.insee || "preset"}.json`.replace(/\s+/g, "-");
    a.click();
    URL.revokeObjectURL(url);
    setPresetMsg({ kind: "info", text: "Préréglage enregistré." });
  };

  const onFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      const s = parsePresetText(await file.text());
      applyPreset(s);
      setPresetMsg({ kind: "info", text: `Préréglage « ${s.commune_name || s.insee} » chargé.` });
      if (s.insee) void loadCommune(false);
    } catch (e) {
      setPresetMsg({ kind: "error", text: e instanceof PresetError ? e.message : "Lecture du fichier impossible." });
    }
    if (fileRef.current) fileRef.current.value = "";
  };

  const over = filesOverLimit(generation.result?.files ?? []);
  return (
    <div className="stack">
      <button
        type="button"
        className="primary big"
        disabled={!info || generation.status === "loading"}
        onClick={() => void generate()}
      >
        {generation.status === "loading" ? "Génération en cours…" : "Générer"}
      </button>
      {!info && <p className="hint">Chargez d'abord les données de la commune.</p>}
      {generation.status === "error" && <Alert>{generation.error}</Alert>}
      {over.map((f) => (
        <Alert key={f.file} kind="warn">
          {overLimitMessage(f)}
        </Alert>
      ))}
      <h4>Préréglage</h4>
      <div className="row">
        <button type="button" onClick={savePreset}>
          Enregistrer (JSON)
        </button>
        <button type="button" onClick={() => fileRef.current?.click()}>
          Charger…
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="application/json,.json"
          hidden
          aria-label="Fichier de préréglage"
          onChange={(e) => void onFile(e.target.files?.[0])}
        />
      </div>
      {presetMsg && <Alert kind={presetMsg.kind}>{presetMsg.text}</Alert>}
    </div>
  );
}
