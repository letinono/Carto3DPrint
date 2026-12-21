import { useStore } from "../store";
import { FilamentSelect, NumberField } from "./ui";

export function FrameSection() {
  const frame = useStore((s) => s.settings.frame);
  const filaments = useStore((s) => s.settings.filaments);
  const setFrame = useStore((s) => s.setFrame);
  return (
    <div className="stack">
      <label className="check">
        <input type="checkbox" checked={frame.enabled} onChange={(e) => setFrame({ enabled: e.target.checked })} />
        <span>Ajouter un cadre</span>
      </label>
      {frame.enabled && (
        <>
          <FilamentSelect
            label="Filament du cadre"
            value={frame.filament}
            filaments={filaments}
            onChange={(filament) => setFrame({ filament })}
          />
          <NumberField label="Marge" unit="mm" min={0} value={frame.margin_mm} onChange={(margin_mm) => setFrame({ margin_mm })} />
          <NumberField
            label="Épaisseur du fond"
            unit="mm"
            min={0.2}
            value={frame.base_thickness_mm}
            onChange={(base_thickness_mm) => setFrame({ base_thickness_mm })}
          />
          <NumberField
            label="Jeu d'ajustement"
            unit="mm"
            min={0}
            step={0.05}
            value={frame.clearance_mm}
            onChange={(clearance_mm) => setFrame({ clearance_mm })}
          />
          <NumberField
            label="Hauteur de la bordure"
            unit="mm"
            min={0}
            value={frame.border_height_mm}
            onChange={(border_height_mm) => setFrame({ border_height_mm })}
          />
          <label className="check">
            <input
              type="checkbox"
              checked={frame.minimal_material}
              onChange={(e) => setFrame({ minimal_material: e.target.checked })}
            />
            <span>Économiser la matière</span>
          </label>
        </>
      )}
    </div>
  );
}

export function RoseSection() {
  const rose = useStore((s) => s.settings.rose);
  const name = useStore((s) => s.settings.commune_name);
  const filaments = useStore((s) => s.settings.filaments);
  const center = useStore((s) => s.preview?.rose_center ?? null);
  const setRose = useStore((s) => s.setRose);
  return (
    <div className="stack">
      <label className="check">
        <input type="checkbox" checked={rose.enabled} onChange={(e) => setRose({ enabled: e.target.checked })} />
        <span>Ajouter une rose des vents et le nom</span>
      </label>
      {rose.enabled && (
        <>
          <label className="field col">
            <span>Texte (par défaut : nom de la commune)</span>
            <input
              className="script"
              value={rose.text ?? ""}
              placeholder={name || "Nom de la commune"}
              onChange={(e) => setRose({ text: e.target.value || null })}
            />
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={rose.show_cardinals}
              onChange={(e) => setRose({ show_cardinals: e.target.checked })}
            />
            <span>Points cardinaux (N, E, S, O)</span>
          </label>
          <FilamentSelect
            label="Filament"
            value={rose.filament}
            filaments={filaments}
            onChange={(filament) => setRose({ filament })}
          />
          <NumberField label="Taille de la rose" unit="mm" min={10} step={1} value={rose.size_mm} onChange={(size_mm) => setRose({ size_mm })} />
          <NumberField
            label="Taille du texte"
            unit="mm"
            min={3}
            step={0.5}
            value={rose.text_size_mm}
            onChange={(text_size_mm) => setRose({ text_size_mm })}
          />
          <NumberField
            label="Encastrement"
            unit="mm"
            min={0.2}
            step={0.1}
            value={rose.recess_mm}
            onChange={(recess_mm) => setRose({ recess_mm })}
          />
          <fieldset className="radios">
            <legend>Placement</legend>
            <label className="check">
              <input
                type="radio"
                name="rose-placement"
                checked={rose.placement === "auto"}
                onChange={() => setRose({ placement: "auto" })}
              />
              <span>Automatique</span>
            </label>
            <label className="check">
              <input
                type="radio"
                name="rose-placement"
                checked={rose.placement === "manual"}
                onChange={() =>
                  setRose({
                    placement: "manual",
                    manual_xy_mm: rose.manual_xy_mm ?? center ?? [0, 0],
                  })
                }
              />
              <span>Manuel (position choisie dans la carte 2D)</span>
            </label>
          </fieldset>
          <p className="hint">Glissez la zone bleue dans la carte 2D pour placer la rose où vous voulez, même dans le cadre.</p>
        </>
      )}
    </div>
  );
}
