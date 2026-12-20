import { strings } from "../strings";
import { BASEMAPS, type Basemap } from "./style";

interface Props {
  value: Basemap;
  onChange: (basemap: Basemap) => void;
}

export function BasemapPicker({ value, onChange }: Props) {
  return (
    <fieldset>
      <legend>{strings.layers.basemap}</legend>
      {BASEMAPS.map((basemap) => (
        <label key={basemap}>
          <input
            type="radio"
            name="basemap"
            value={basemap}
            checked={basemap === value}
            onChange={() => {
              onChange(basemap);
            }}
          />
          {strings.basemaps[basemap]}
        </label>
      ))}
    </fieldset>
  );
}
