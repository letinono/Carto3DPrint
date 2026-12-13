import type { LayerGroup, LayerInfo, LayerSetting } from "../api/client";

export const GROUP_LABELS: Record<LayerGroup, string> = {
  buildings: "Bâtiments",
  roads: "Routes",
  rail: "Voies ferrées",
  water: "Eau",
  vegetation: "Végétation",
  parking: "Parkings",
  plazas: "Places",
  boundaries: "Limites",
};

export const GROUP_ORDER: LayerGroup[] = [
  "buildings",
  "roads",
  "rail",
  "water",
  "vegetation",
  "parking",
  "plazas",
  "boundaries",
];

export const MODE_LABELS = {
  flush: "Affleurant",
  recessed: "En creux",
  raised: "En relief",
} as const;

/** Identifiants de couche d'un groupe, du plus prioritaire (devant) au moins. */
export function groupLayerIds(
  layers: LayerSetting[],
  infos: LayerInfo[],
  group: LayerGroup,
): string[] {
  const ids = new Set(infos.filter((i) => i.group === group).map((i) => i.id));
  return layers
    .filter((l) => ids.has(l.id))
    .sort((a, b) => b.priority - a.priority)
    .map((l) => l.id);
}

/**
 * Applique un nouvel ordre (devant -> derrière) à un sous-ensemble de couches en réutilisant
 * l'ensemble de priorités qu'elles occupaient : les rapports avec les autres groupes sont conservés.
 */
export function applyOrder(layers: LayerSetting[], orderedIds: string[]): LayerSetting[] {
  const byId = new Map(layers.map((l) => [l.id, l]));
  const pool = orderedIds
    .map((id) => byId.get(id)?.priority)
    .filter((p): p is number => p !== undefined)
    .sort((a, b) => b - a);
  // Priorités identiques : on les écarte pour que l'ordre soit strict.
  for (let i = 1; i < pool.length; i++) {
    const prev = pool[i - 1] as number;
    if ((pool[i] as number) >= prev) pool[i] = prev - 1;
  }
  const next = new Map<string, number>();
  orderedIds.forEach((id, i) => {
    const p = pool[i];
    if (p !== undefined) next.set(id, p);
  });
  return layers.map((l) => (next.has(l.id) ? { ...l, priority: next.get(l.id) as number } : l));
}

/** Déplace `activeId` à la position de `overId` dans l'ordre du groupe et recalcule les priorités. */
export function reorderPriorities(
  layers: LayerSetting[],
  groupIds: string[],
  activeId: string,
  overId: string,
): LayerSetting[] {
  const from = groupIds.indexOf(activeId);
  const to = groupIds.indexOf(overId);
  if (from < 0 || to < 0 || from === to) return layers;
  const order = groupIds.slice();
  order.splice(from, 1);
  order.splice(to, 0, activeId);
  return applyOrder(layers, order);
}
