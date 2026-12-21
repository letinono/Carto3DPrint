import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { FilamentsSection } from "../components/FilamentsSection";
import { GenerateSection } from "../components/GenerateSection";
import { LayersSection } from "../components/LayersSection";
import { PlaceSection } from "../components/PlaceSection";
import { PartToggles } from "../components/Viewer3D";
import { QuantitiesTable, Results } from "../components/Results";
import { Attribution } from "../components/ui";
import { MOCK_INFO, mockGenerate } from "../../mocks/fixtures";
import { initialState, useStore } from "../store";
import { installMockFetch } from "./mockFetch";

async function loadPantin() {
  useStore.getState().setCommune("93055", "Pantin");
  await useStore.getState().loadCommune();
}

beforeEach(() => {
  useStore.setState(initialState());
  installMockFetch();
});

describe("PlaceSection", () => {
  it("propose des communes (debounce) puis charge les données", async () => {
    const user = userEvent.setup();
    render(<PlaceSection />);
    const load = screen.getByRole("button", { name: "Charger les données OSM" });
    expect(load).toBeDisabled();
    await user.type(screen.getByRole("combobox"), "Pant");
    const option = await screen.findByRole("option", { name: /Pantin/ }, { timeout: 2000 });
    await user.click(within(option).getByRole("button"));
    expect(useStore.getState().settings.insee).toBe("93055");
    await user.click(screen.getByRole("button", { name: "Charger les données OSM" }));
    await waitFor(() => expect(useStore.getState().load.status).toBe("done"));
    expect(await screen.findByText(/5 couches détectées/)).toBeInTheDocument();
  });

  it("affiche l'erreur de chargement", async () => {
    const user = userEvent.setup();
    useStore.getState().setCommune("00000", "Ailleurs");
    render(<PlaceSection />);
    await user.click(screen.getByRole("button", { name: "Charger les données OSM" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Overpass indisponible");
  });

  it("affiche l'avertissement de repli sur le cache", async () => {
    installMockFetch((method, url) =>
      method === "POST" && url.startsWith("/api/load/")
        ? { status: 200, body: { ...MOCK_INFO, from_cache: true, warning: "Ancienne version du cache conservée." } }
        : undefined,
    );
    await loadPantin();
    render(<PlaceSection />);
    expect(screen.getByRole("status")).toHaveTextContent("Ancienne version du cache");
  });

  it("propose les liens d'import puis importe un fichier JSON", async () => {
    const user = userEvent.setup();
    useStore.getState().setCommune("93055", "Pantin");
    render(<PlaceSection />);
    await user.click(screen.getByText(/Importer un fichier OSM/));
    expect(await screen.findByRole("link", { name: "via overpass-api.de" })).toHaveAttribute(
      "href",
      expect.stringContaining("interpreter?data="),
    );
    expect(screen.getByRole("link", { name: "overpass-turbo" })).toBeInTheDocument();
    const file = new File(['{"elements":[]}'], "pantin.json", { type: "application/json" });
    await user.upload(screen.getByLabelText("Fichier JSON Overpass"), file);
    await waitFor(() => expect(useStore.getState().load.status).toBe("done"));
    expect(useStore.getState().info?.insee).toBe("93055");
  });
});

describe("LayersSection", () => {
  it("invite à charger la commune d'abord", () => {
    render(<LayersSection />);
    expect(screen.getByText(/Chargez d'abord/)).toBeInTheDocument();
  });

  it("regroupe les couches, compte les éléments et applique les changements", async () => {
    await loadPantin();
    const user = userEvent.setup();
    render(<LayersSection />);
    expect(screen.getByText("Routes")).toBeInTheDocument();
    expect(screen.getByText("Bâtiments", { selector: "legend" })).toBeInTheDocument();
    const row = screen.getByTestId("layer-roads_minor");
    expect(within(row).getByText("12 él.")).toBeInTheDocument();
    // Largeur des lignes : minimum 0,4.
    const width = within(row).getByLabelText(/^Largeur/) as HTMLInputElement;
    expect(width.min).toBe("0.4");
    await user.selectOptions(within(row).getByLabelText("Mode Rues"), "raised");
    expect(useStore.getState().settings.layers.find((l) => l.id === "roads_minor")?.mode).toBe("raised");
    expect(within(row).getByLabelText(/^Hauteur/)).toBeInTheDocument();
    await user.click(within(row).getByRole("checkbox"));
    expect(useStore.getState().settings.layers.find((l) => l.id === "roads_minor")?.enabled).toBe(false);
  });

  it("propose les filaments de la section 5", async () => {
    await loadPantin();
    render(<LayersSection />);
    const sel = screen.getByLabelText("Filament Eau") as HTMLSelectElement;
    expect(sel.options.length).toBe(useStore.getState().settings.filaments.length);
  });
});

describe("FilamentsSection", () => {
  it("affiche la table éditable et propage le changement", () => {
    render(<FilamentsSection />);
    const name = screen.getByLabelText("Nom du filament 13103") as HTMLInputElement;
    fireEvent.change(name, { target: { value: "Rouge vif" } });
    expect(useStore.getState().settings.filaments[0]?.name).toBe("Rouge vif");
    fireEvent.change(screen.getByLabelText("Type du filament 30503"), { target: { value: "PLA" } });
    expect(useStore.getState().settings.filaments.find((f) => f.code === "30503")?.type).toBe("PLA");
  });

  it("alerte quand un fichier dépasse 4 filaments", () => {
    const g = mockGenerate(useStore.getState().settings);
    g.files = [{ file: "B", label: "Carte", filaments: ["a", "b", "c", "d", "e"], n_filaments: 5, over_ams_limit: true }];
    act(() => useStore.setState({ generation: { status: "done", error: null, result: g } }));
    render(<FilamentsSection />);
    expect(screen.getByRole("status")).toHaveTextContent(/5 filaments.*AMS/);
  });

  it("ajoute et supprime un filament", async () => {
    const user = userEvent.setup();
    render(<FilamentsSection />);
    const n = useStore.getState().settings.filaments.length;
    await user.click(screen.getByRole("button", { name: "Ajouter un filament" }));
    expect(useStore.getState().settings.filaments).toHaveLength(n + 1);
    await user.click(screen.getByRole("button", { name: "Supprimer le filament F1" }));
    expect(useStore.getState().settings.filaments).toHaveLength(n);
  });
});

describe("Résultats", () => {
  it("affiche quantités, totaux, téléchargements et attribution", () => {
    const g = mockGenerate(useStore.getState().settings, "j1");
    act(() => useStore.setState({ generation: { status: "done", error: null, result: g } }));
    render(<Results />);
    expect(screen.getByRole("link", { name: /A\.3mf/ })).toHaveAttribute("href", "/api/jobs/j1/A.3mf");
    expect(screen.getByRole("link", { name: /B\.3mf/ })).toHaveAttribute("href", "/api/jobs/j1/B.3mf");
    expect(screen.getByRole("link", { name: /C\.3mf/ })).toHaveAttribute("href", "/api/jobs/j1/C.3mf");
    expect(screen.getByRole("link", { name: /PNG/ })).toHaveAttribute("href", "/api/jobs/j1/preview.png");
    expect(screen.getByText("Total")).toBeInTheDocument();
    expect(screen.getByText(/IGN · Base Adresse Nationale/)).toBeInTheDocument();
  });

  it("tableau : une ligne par pièce", () => {
    const g = mockGenerate(useStore.getState().settings);
    render(<QuantitiesTable result={g} />);
    expect(screen.getAllByRole("row")).toHaveLength(g.quantities.length + 2);
  });
});

describe("GenerateSection", () => {
  it("désactive « Générer » sans données, puis génère", async () => {
    const user = userEvent.setup();
    render(<GenerateSection />);
    expect(screen.getByRole("button", { name: "Générer" })).toBeDisabled();
    await act(loadPantin);
    await user.click(screen.getByRole("button", { name: "Générer" }));
    await waitFor(() => expect(useStore.getState().generation.status).toBe("done"));
    // l'aperçu 3D est à jour, puis périmé dès qu'un réglage change (ex. rose déplacée)
    expect(useStore.getState().generatedFor).toBe(useStore.getState().settings);
    act(() => useStore.getState().setRose({ placement: "manual", manual_xy_mm: [10, 10] }));
    expect(useStore.getState().generatedFor).not.toBe(useStore.getState().settings);
  });

  it("recharge un préréglage JSON et rejette un fichier invalide", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<GenerateSection />);
    const input = screen.getByLabelText("Fichier de préréglage");
    await user.upload(input, new File(["{pas json"], "x.json", { type: "application/json" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("JSON valide");
    const preset = JSON.stringify({ format: "cartogen-preset", version: 1, settings: { insee: "93055", commune_name: "Pantin", map: { relief: true } } });
    await user.upload(input, new File([preset], "p.json", { type: "application/json" }));
    await waitFor(() => expect(useStore.getState().settings.map.relief).toBe(true));
    await waitFor(() => expect(useStore.getState().info?.insee).toBe("93055"));
  });
});

describe("Vue 3D", () => {
  it("permet d'afficher/masquer chaque pièce par nom de nœud", async () => {
    const user = userEvent.setup();
    const g = mockGenerate(useStore.getState().settings);
    const toggled: string[] = [];
    render(<PartToggles parts={g.parts} hidden={new Set(["carte/sol"])} onToggle={(n) => toggled.push(n)} />);
    const boxes = screen.getAllByRole("checkbox") as HTMLInputElement[];
    expect(boxes).toHaveLength(g.parts.length);
    expect(boxes[0]!.checked).toBe(false);
    await user.click(boxes[1]!);
    expect(toggled).toEqual([g.parts[1]!.glb_node]);
  });
});

describe("Attribution", () => {
  it("cite OSM, IGN et BAN", () => {
    render(<Attribution />);
    expect(screen.getByText("© les contributeurs OpenStreetMap, ODbL · IGN · Base Adresse Nationale")).toBeInTheDocument();
  });
});
