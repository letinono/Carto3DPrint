import { useStore } from "../store";
import { FilamentSelect, NumberField } from "./ui";

export function MapSection() {
  const map = useStore((s) => s.settings.map);
  const filaments = useStore((s) => s.settings.filaments);
  const setMap = useStore((s) => s.setMap);
  return (
    <div className="stack">
      <label className="check">
        <input type="checkbox" checked={map.relief} onChange={(e) => setMap({ relief: e.target.checked })} />
        <span>Relief du terrain (IGN)</span>
      </label>
      {map.relief && (
        <NumberField
          label="Exagération verticale"
          value={map.vertical_exaggeration}
          min={0.1}
          step={0.1}
          unit="×"
          onChange={(vertical_exaggeration) => setMap({ vertical_exaggeration })}
        />
      )}
      <NumberField
        label="Taille maximale"
        value={map.max_size_mm}
        min={20}
        max={256}
        step={5}
        unit="mm"
        onChange={(max_size_mm) => setMap({ max_size_mm })}
      />
      <NumberField
        label="Épaisseur du sol"
        value={map.ground_thickness_mm}
        min={0.4}
        step={0.2}
        unit="mm"
        onChange={(ground_thickness_mm) => setMap({ ground_thickness_mm })}
      />
      <FilamentSelect
        label="Filament du sol"
        value={map.ground_filament}
        filaments={filaments}
        onChange={(ground_filament) => setMap({ ground_filament })}
      />
      <h4>Bâtiments</h4>
      <FilamentSelect
        label="Filament des bâtiments"
        value={map.building_filament}
        filaments={filaments}
        onChange={(building_filament) => setMap({ building_filament })}
      />
      <NumberField
        label="Échelle des hauteurs"
        value={map.building_scale_mm_per_m}
        min={0.01}
        step={0.01}
        unit="mm/m"
        onChange={(building_scale_mm_per_m) => setMap({ building_scale_mm_per_m })}
      />
      <NumberField
        label="Plafond de hauteur"
        value={map.building_cap_mm}
        min={0.4}
        step={0.5}
        unit="mm"
        onChange={(building_cap_mm) => setMap({ building_cap_mm })}
      />
      <NumberField
        label="Dilatation"
        value={map.building_dilation_mm}
        min={0}
        step={0.1}
        unit="mm"
        onChange={(building_dilation_mm) => setMap({ building_dilation_mm })}
      />
      <NumberField
        label="Hauteur par défaut"
        value={map.building_default_height_m}
        min={1}
        step={1}
        unit="m"
        onChange={(building_default_height_m) => setMap({ building_default_height_m })}
      />
    </div>
  );
}
