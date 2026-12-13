/**
 * Serveur d'API factice pour développer sans backend : `npm run mock` (port 8000, comme le vrai).
 * Réservé au développement.
 */
import { createServer } from "node:http";
import { handleMock, mockGenerate } from "./fixtures";
import type { Settings } from "../src/api/client";

const PORT = Number(process.env.MOCK_PORT ?? 8000);

/** GLB minimal : un pavé par pièce, nœuds nommés comme `glb_node`, repère Z vers le haut (mm). */
export function buildGlb(nodes: { name: string; color: string; box: [number, number, number, number, number, number] }[]): Buffer {
  const meshes: unknown[] = [];
  const accessors: unknown[] = [];
  const views: unknown[] = [];
  const materials: unknown[] = [];
  const gnodes: unknown[] = [];
  let posOffset = 0;
  const bins: Buffer[] = [];
  nodes.forEach((n, k) => {
    const [x0, y0, z0, x1, y1, z1] = n.box;
    const v = [
      [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
      [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
    ];
    const f = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7];
    const pb = Buffer.alloc(8 * 12);
    v.forEach((p, i) => p.forEach((c, j) => pb.writeFloatLE(c, i * 12 + j * 4)));
    const ib = Buffer.alloc(f.length * 2);
    f.forEach((c, i) => ib.writeUInt16LE(c, i * 2));
    const pad = (b: Buffer) => Buffer.concat([b, Buffer.alloc((4 - (b.length % 4)) % 4)]);
    const pStart = posOffset;
    bins.push(pad(pb));
    posOffset += pad(pb).length;
    const iStart = posOffset;
    bins.push(pad(ib));
    posOffset += pad(ib).length;
    views.push({ buffer: 0, byteOffset: pStart, byteLength: pb.length, target: 34962 });
    views.push({ buffer: 0, byteOffset: iStart, byteLength: ib.length, target: 34963 });
    const min = [x0, y0, z0];
    const max = [x1, y1, z1];
    accessors.push({ bufferView: k * 2, componentType: 5126, count: 8, type: "VEC3", min, max });
    accessors.push({ bufferView: k * 2 + 1, componentType: 5123, count: f.length, type: "SCALAR" });
    const rgb = [1, 3, 5].map((i) => parseInt(n.color.slice(i, i + 2), 16) / 255);
    materials.push({ pbrMetallicRoughness: { baseColorFactor: [...rgb, 1], metallicFactor: 0, roughnessFactor: 0.8 } });
    meshes.push({ primitives: [{ attributes: { POSITION: k * 2 }, indices: k * 2 + 1, material: k }] });
    gnodes.push({ name: n.name, mesh: k });
  });
  const bin = Buffer.concat(bins);
  const json = {
    asset: { version: "2.0" },
    scene: 0,
    scenes: [{ nodes: gnodes.map((_, i) => i) }],
    nodes: gnodes,
    meshes,
    materials,
    accessors,
    bufferViews: views,
    buffers: [{ byteLength: bin.length }],
  };
  let jb = Buffer.from(JSON.stringify(json));
  jb = Buffer.concat([jb, Buffer.alloc((4 - (jb.length % 4)) % 4, 0x20)]);
  const total = 12 + 8 + jb.length + 8 + bin.length;
  const head = Buffer.alloc(12);
  head.write("glTF", 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(total, 8);
  const ch = (len: number, type: string) => {
    const b = Buffer.alloc(8);
    b.writeUInt32LE(len, 0);
    b.write(type, 4, "latin1");
    return b;
  };
  return Buffer.concat([head, ch(jb.length, "JSON"), jb, ch(bin.length, "BIN\0"), bin]);
}

const PNG_1PX = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

const BOXES: Record<string, [number, number, number, number, number, number]> = {
  "carte/sol": [-80, -60, 0, 80, 60, 2],
  "carte/batiments": [-60, -40, 2, 20, 20, 8],
  "carte/mise-en-avant": [30, 10, 2, 44, 24, 10],
  "cadre/bordure": [-84, -64, -0.8, 84, 64, 0],
  "rose/texte": [50, -55, 2, 75, -35, 2.4],
};

const server = createServer((req, res) => {
  const url = req.url ?? "/";
  const m = /^\/api\/jobs\/([^/]+)\/(.+)$/.exec(url);
  if (m && req.method === "GET") {
    const name = m[2] as string;
    if (name === "scene.glb") {
      const parts = mockGenerate({ ...(lastSettings as Settings) }, m[1]).parts;
      const glb = buildGlb(parts.map((p) => ({ name: p.glb_node, color: p.color, box: BOXES[p.glb_node] ?? [0, 0, 0, 5, 5, 5] })));
      res.writeHead(200, { "Content-Type": "model/gltf-binary" }).end(glb);
    } else if (name === "preview.png") {
      res.writeHead(200, { "Content-Type": "image/png" }).end(PNG_1PX);
    } else {
      res.writeHead(200, { "Content-Type": "application/vnd.ms-package.3dmanufacturing-3dmodel+xml" }).end("mock 3mf");
    }
    return;
  }
  const chunks: Buffer[] = [];
  req.on("data", (c: Buffer) => chunks.push(c));
  req.on("end", () => {
    let body: unknown;
    try {
      body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : undefined;
    } catch {
      res.writeHead(422, { "Content-Type": "application/json" }).end(JSON.stringify({ detail: "JSON invalide" }));
      return;
    }
    if (url.startsWith("/api/generate") && body) lastSettings = body as Settings;
    const r = handleMock(req.method ?? "GET", url, body);
    res
      .writeHead(r.status, { "Content-Type": "application/json; charset=utf-8" })
      .end(JSON.stringify(r.body));
  });
});

let lastSettings: Settings = {
  version: 1, insee: "93055", commune_name: "Pantin", layers: [], filaments: [],
  highlight: { osm_id: null, filament: "13103", extra_height_mm: 2, address: null },
  map: { relief: false, vertical_exaggeration: 1.5, max_size_mm: 200, ground_thickness_mm: 2, ground_filament: "10102", nozzle_mm: 0.4, layer_height_mm: 0.2, building_scale_mm_per_m: 0.15, building_cap_mm: 6, building_dilation_mm: 0.4, building_default_height_m: 9, building_filament: "10102" },
  frame: { enabled: true, filament: "10401", margin_mm: 3, base_thickness_mm: 0.8, clearance_mm: 0.25, border_height_mm: 1.5, minimal_material: false },
  rose: { enabled: true, text: null, font: "great-vibes", show_cardinals: true, size_mm: 30, text_size_mm: 8, filament: "10401", placement: "auto", manual_xy_mm: null, recess_mm: 0.4, clearance_mm: 0.2 },
};

server.listen(PORT, "127.0.0.1", () => console.log(`API factice Cartogen sur http://127.0.0.1:${PORT}`));
