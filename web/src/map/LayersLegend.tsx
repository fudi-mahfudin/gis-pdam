import { strings } from "../strings";
import { LAYER_GROUPS, legendSwatches, type LayerGroup, type Swatch } from "./layers";
import { networkStyle } from "./style";

// Swatch colours only: the tile URLs in this copy are never fetched.
const style = networkStyle("");

interface Props {
  shown: ReadonlySet<LayerGroup>;
  onToggle: (group: LayerGroup) => void;
}

function SwatchList({ group, swatches }: { group: LayerGroup; swatches: Swatch[] }) {
  const labels = strings.layers.codes[group];
  return (
    <ul className="legend-swatches">
      {swatches.map(({ code, colour }) => (
        <li key={code ?? colour}>
          <span className="swatch" style={{ background: colour }} />
          {code && labels ? labels[code] : null}
        </li>
      ))}
    </ul>
  );
}

/** On/off per network layer, each with its legend (docs/spec/ui.md § Layout). */
export function LayersLegend({ shown, onToggle }: Props) {
  return (
    <fieldset>
      <legend>{strings.layers.network}</legend>
      {LAYER_GROUPS.map((group) => (
        <div key={group} className="legend-group">
          <label>
            <input
              type="checkbox"
              checked={shown.has(group)}
              onChange={() => {
                onToggle(group);
              }}
            />
            {strings.layers.groups[group]}
          </label>
          <SwatchList group={group} swatches={legendSwatches(style, group)} />
        </div>
      ))}
    </fieldset>
  );
}
