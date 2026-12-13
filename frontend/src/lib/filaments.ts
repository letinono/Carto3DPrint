import type { FileSummary } from "../api/client";

export const AMS_LIMIT = 4;

/** Fichiers dont le nombre de filaments dépasse la limite de l'AMS (4). */
export function filesOverLimit(files: FileSummary[]): FileSummary[] {
  return files.filter(
    (f) => f.over_ams_limit || f.n_filaments > AMS_LIMIT || f.filaments.length > AMS_LIMIT,
  );
}

export function overLimitMessage(f: FileSummary): string {
  const n = Math.max(f.n_filaments, f.filaments.length);
  return `Le fichier ${f.file} (${f.label}) utilise ${n} filaments : l'AMS en accepte ${AMS_LIMIT}. Réduisez le nombre de filaments distincts (couches, cadre, rose).`;
}

export function nextFilamentCode(codes: string[]): string {
  let n = 1;
  while (codes.includes(`F${n}`)) n++;
  return `F${n}`;
}
