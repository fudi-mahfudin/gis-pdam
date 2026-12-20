import { strings } from "../strings";
import type { Tool } from "./drawing";

interface Props {
  tool: Tool | null;
  onChange: (tool: Tool | null) => void;
}

const TOOLS: readonly Tool[] = ["draw-pipe", "place-node", "add-customer", "move", "delete"];
const LABEL: Record<Tool, string> = {
  "draw-pipe": strings.edit.drawPipe,
  "place-node": strings.edit.placeNode,
  move: strings.edit.move,
  delete: strings.edit.delete,
  "add-customer": strings.edit.addCustomer,
};

/** The header's edit tools, shown only in Edit Mode; clicking the active one turns it off. */
export function EditTools({ tool, onChange }: Props) {
  return (
    <span className="edit-tools" role="group" aria-label={strings.edit.tools}>
      {TOOLS.map((each) => (
        <button
          key={each}
          type="button"
          aria-pressed={tool === each}
          onClick={() => {
            onChange(tool === each ? null : each);
          }}
        >
          {LABEL[each]}
        </button>
      ))}
    </span>
  );
}
