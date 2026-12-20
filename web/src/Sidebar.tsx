import type { ComponentProps, ReactNode } from "react";
import { EditModePanel } from "./edit/EditMode";
import { FeatureSection } from "./feature/FeatureSection";
import { LayersSection } from "./map/LayersSection";
import type { Selection } from "./map/selection";
import type { useLayers } from "./map/useLayers";

interface Props {
  edit: ComponentProps<typeof EditModePanel>["edit"];
  selection: Selection | null;
  actions: ReactNode;
  layers: ReturnType<typeof useLayers>;
}

/** The left sidebar (ui.md § Layout): the Edit Mode tool panel, Feature, Layers & legend. */
export function Sidebar({ edit, selection, actions, layers }: Props) {
  return (
    <aside className="sidebar">
      <EditModePanel edit={edit} />
      <FeatureSection selection={selection} actions={actions} editing={edit.form} />
      <LayersSection
        shown={layers.shown}
        onToggle={layers.toggle}
        catalogue={layers.catalogue}
        specs={layers.specs}
        onFilter={layers.setSpec}
        basemap={layers.basemap}
        onBasemap={layers.setBasemap}
      />
    </aside>
  );
}
