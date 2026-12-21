import { Bounds, OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Component, Suspense, useEffect, useState, type ReactNode } from "react";
import type { PartInfo } from "../api/client";
import { useStore } from "../store";
import { Alert, Attribution } from "./ui";

function Model({ url, hidden, zUp }: { url: string; hidden: Set<string>; zUp: boolean }) {
  const gltf = useGLTF(url);
  useEffect(() => {
    gltf.scene.traverse((o) => {
      // GLTFLoader assainit les noms ("carte/sol" -> "cartesol") et garde l'original dans userData.name.
      const original = typeof o.userData?.name === "string" ? o.userData.name : o.name;
      if (original) o.visible = !hidden.has(original);
    });
  }, [gltf, hidden]);
  return (
    <Bounds fit clip observe margin={1.3}>
      <group rotation={zUp ? [-Math.PI / 2, 0, 0] : [0, 0, 0]}>
        <primitive object={gltf.scene} />
      </group>
    </Bounds>
  );
}

class Boundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) {
    return { error: e instanceof Error ? e.message : "erreur inconnue" };
  }
  render() {
    if (this.state.error)
      return <Alert>Impossible d'afficher le modèle 3D : {this.state.error}</Alert>;
    return this.props.children;
  }
}

export function PartToggles({
  parts,
  hidden,
  onToggle,
}: {
  parts: PartInfo[];
  hidden: Set<string>;
  onToggle: (node: string) => void;
}) {
  return (
    <ul className="parts">
      {parts.map((p) => (
        <li key={`${p.file}-${p.glb_node}`}>
          <label className="check">
            <input type="checkbox" checked={!hidden.has(p.glb_node)} onChange={() => onToggle(p.glb_node)} />
            <i className="swatch" style={{ background: p.color }} />
            <span>
              {p.file} · {p.name}
            </span>
          </label>
        </li>
      ))}
    </ul>
  );
}

export function Viewer3D() {
  const result = useStore((s) => s.generation.result);
  const status = useStore((s) => s.generation.status);
  const stale = useStore((s) => s.generatedFor !== null && s.generatedFor !== s.settings);
  const generate = useStore((s) => s.generate);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [zUp, setZUp] = useState(false);

  useEffect(() => setHidden(new Set()), [result?.job_id]);

  if (!result) {
    return (
      <div className="viewer-empty">
        <Alert kind="info">
          {status === "loading"
            ? "Génération en cours…"
            : "Cliquez sur « Générer » pour afficher l'aperçu 3D."}
        </Alert>
        <Attribution />
      </div>
    );
  }
  const toggle = (n: string) =>
    setHidden((h) => {
      const next = new Set(h);
      if (!next.delete(n)) next.add(n);
      return next;
    });

  return (
    <div className="viewer">
      {stale && (
        <div className="viewer-stale">
          <Alert kind="warn">
            Les réglages ont changé depuis la génération : cet aperçu 3D n'est plus à jour.{" "}
            <button type="button" onClick={() => void generate()}>
              Régénérer
            </button>
          </Alert>
        </div>
      )}
      <Boundary>
        <Canvas camera={{ position: [0, 150, 180], fov: 40 }} data-testid="canvas3d">
          <color attach="background" args={["#eceae4"]} />
          <ambientLight intensity={0.7} />
          <directionalLight position={[100, 150, 200]} intensity={1.6} />
          <directionalLight position={[-120, -80, 60]} intensity={0.5} />
          <Suspense fallback={null}>
            <Model url={result.glb_url} hidden={hidden} zUp={zUp} />
          </Suspense>
          <OrbitControls makeDefault />
        </Canvas>
      </Boundary>
      <aside className="viewer-parts">
        <h4>Pièces</h4>
        <PartToggles parts={result.parts} hidden={hidden} onToggle={toggle} />
        <label className="check">
          <input type="checkbox" checked={zUp} onChange={(e) => setZUp(e.target.checked)} />
          <span>Axe vertical Z du fichier</span>
        </label>
      </aside>
      <Attribution />
    </div>
  );
}

