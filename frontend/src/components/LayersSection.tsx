import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import type { Filament, LayerInfo, LayerMode, LayerSetting } from "../api/client";
import { MIN_LINE_WIDTH_MM } from "../lib/defaults";
import { GROUP_LABELS, GROUP_ORDER, MODE_LABELS, groupLayerIds } from "../lib/layers";
import { useStore } from "../store";
import { FilamentSelect, NumberField } from "./ui";

function LayerRow({
  info,
  setting,
  filaments,
  onChange,
}: {
  info: LayerInfo;
  setting: LayerSetting;
  filaments: Filament[];
  onChange: (patch: Partial<LayerSetting>) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: info.id,
  });
  const style = { transform: CSS.Transform.toString(transform), transition, opacity: isDragging ? 0.6 : 1 };
  return (
    <li ref={setNodeRef} style={style} className="layer-row" data-testid={`layer-${info.id}`}>
      <div className="row">
        <button
          type="button"
          className="handle"
          aria-label={`Déplacer la couche ${info.label}`}
          {...attributes}
          {...listeners}
        >
          ⠿
        </button>
        <label className="check">
          <input
            type="checkbox"
            checked={setting.enabled}
            onChange={(e) => onChange({ enabled: e.target.checked })}
          />
          <span>{info.label}</span>
        </label>
        <small className="count">{info.count} él.</small>
      </div>
      {setting.enabled && (
        <div className="layer-opts">
          <FilamentSelect
            compact
            label={`Filament ${info.label}`}
            value={setting.filament}
            filaments={filaments}
            onChange={(filament) => onChange({ filament })}
          />
          <select
            aria-label={`Mode ${info.label}`}
            value={setting.mode}
            onChange={(e) => onChange({ mode: e.target.value as LayerMode })}
          >
            {(Object.keys(MODE_LABELS) as LayerMode[]).map((m) => (
              <option key={m} value={m}>
                {MODE_LABELS[m]}
              </option>
            ))}
          </select>
          <NumberField
            label="Profondeur"
            unit="mm"
            min={0}
            step={0.1}
            value={setting.depth_mm}
            onChange={(depth_mm) => onChange({ depth_mm })}
          />
          {setting.mode === "raised" && (
            <NumberField
              label="Hauteur"
              unit="mm"
              min={0}
              step={0.1}
              value={setting.height_mm}
              onChange={(height_mm) => onChange({ height_mm })}
            />
          )}
          {info.is_line && (
            <NumberField
              label="Largeur"
              unit="mm"
              min={MIN_LINE_WIDTH_MM}
              step={0.1}
              value={setting.width_mm ?? info.default_width_mm ?? MIN_LINE_WIDTH_MM}
              onChange={(width_mm) => onChange({ width_mm })}
            />
          )}
        </div>
      )}
    </li>
  );
}

export function LayersSection() {
  const info = useStore((s) => s.info);
  const layers = useStore((s) => s.settings.layers);
  const filaments = useStore((s) => s.settings.filaments);
  const updateLayer = useStore((s) => s.updateLayer);
  const moveLayer = useStore((s) => s.moveLayer);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  if (!info) return <p className="hint">Chargez d'abord les données de la commune (section 1).</p>;

  const onDragEnd = (group: string) => (e: DragEndEvent) => {
    if (e.over && e.active.id !== e.over.id) moveLayer(group, String(e.active.id), String(e.over.id));
  };

  return (
    <div className="stack">
      <p className="hint">
        Dans chaque groupe, la couche la plus haute passe devant les autres. Glissez ⠿ pour changer l'ordre de
        priorité.
      </p>
      {GROUP_ORDER.map((group) => {
        const ids = groupLayerIds(layers, info.layers, group);
        if (!ids.length) return null;
        return (
          <fieldset key={group} className="group">
            <legend>{GROUP_LABELS[group]}</legend>
            <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd(group)}>
              <SortableContext items={ids} strategy={verticalListSortingStrategy}>
                <ul className="layer-list">
                  {ids.map((id) => {
                    const li = info.layers.find((l) => l.id === id);
                    const ls = layers.find((l) => l.id === id);
                    if (!li || !ls) return null;
                    return (
                      <LayerRow
                        key={id}
                        info={li}
                        setting={ls}
                        filaments={filaments}
                        onChange={(patch) => updateLayer(id, patch)}
                      />
                    );
                  })}
                </ul>
              </SortableContext>
            </DndContext>
          </fieldset>
        );
      })}
    </div>
  );
}
