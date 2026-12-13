import { lazy, Suspense } from "react";
import { useStore } from "./store";
import { FilamentsSection, useLoadFilamentDefaults } from "./components/FilamentsSection";
import { FrameSection, RoseSection } from "./components/FrameRoseSections";
import { GenerateSection } from "./components/GenerateSection";
import { HighlightSection } from "./components/HighlightSection";
import { LayersSection } from "./components/LayersSection";
import { Map2D } from "./components/Map2D";
import { MapSection } from "./components/MapSection";
import { PlaceSection } from "./components/PlaceSection";
import { Results } from "./components/Results";
import { Section } from "./components/ui";

const Viewer3D = lazy(() => import("./components/Viewer3D").then((m) => ({ default: m.Viewer3D })));

export default function App() {
  useLoadFilamentDefaults();
  const tab = useStore((s) => s.tab);
  const setTab = useStore((s) => s.setTab);

  return (
    <div className="app">
      <aside className="panel">
        <h1>Cartogen</h1>
        <p className="subtitle">Cartes 3D de communes françaises pour Bambu Lab A1</p>
        <Section num={1} title="Lieu" defaultOpen>
          <PlaceSection />
        </Section>
        <Section num={2} title="Bâtiment mis en avant">
          <HighlightSection />
        </Section>
        <Section num={3} title="Couches">
          <LayersSection />
        </Section>
        <Section num={4} title="Paramètres de la carte">
          <MapSection />
        </Section>
        <Section num={5} title="Filaments">
          <FilamentsSection />
        </Section>
        <Section num={6} title="Cadre">
          <FrameSection />
        </Section>
        <Section num={7} title="Rose des vents et nom">
          <RoseSection />
        </Section>
        <Section num={8} title="Génération" defaultOpen>
          <GenerateSection />
        </Section>
      </aside>
      <main className="main">
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={tab === "map"} onClick={() => setTab("map")}>
            Carte 2D
          </button>
          <button role="tab" aria-selected={tab === "3d"} onClick={() => setTab("3d")}>
            3D
          </button>
        </div>
        <div className="tab-content">
          {/* La carte reste montée pour conserver sa vue ; on la masque simplement. */}
          <div className="pane" hidden={tab !== "map"}>
            <Map2D />
          </div>
          {tab === "3d" && (
            <div className="pane">
              <Suspense fallback={<p className="hint">Chargement de la vue 3D…</p>}>
                <Viewer3D />
              </Suspense>
            </div>
          )}
        </div>
        <Results />
      </main>
    </div>
  );
}
