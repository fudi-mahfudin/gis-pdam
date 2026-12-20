/** Edit Mode's strings, part of `strings` (src/strings.ts). */
export const edit = {
  mode: "Edit Mode",
  tools: "Edit tools",
  drawPipe: "Draw Pipe",
  placeNode: "Place Node on Pipe",
  move: "Move",
  delete: "Delete",
  addCustomer: "Add Customer",
  hints: {
    none: "Edit Mode: choose a tool in the header.",
    "draw-pipe":
      "Draw Pipe: click the vertices; it snaps to Nodes and Pipes (≈10 px). Ending on a Pipe makes a tee. Double-click or Enter finishes, Esc cancels.",
    "place-node":
      "Place Node on Pipe: click on a Pipe to split it there with the chosen Node. A Hydrant goes on a dead-end Junction instead, and replaces it.",
    move: "Move: drag a Node (its Pipe ends follow), an inner vertex of a Pipe (its ends stay on their Nodes) or a Customer (it keeps its Pipe).",
    delete:
      "Delete: click a Node, a Customer or a Pipe to delete it. A Node between two matching Pipes merges them.",
    "add-customer":
      "Add Customer: click at the meter. The Pipe is the nearest In Service Distribution or Service Pipe; Pick on map changes it.",
  },
  zoomIn: "Zoom in further to edit: not every Pipe and Node is drawn at this zoom.",
  missed: "That click was not on a Pipe: click on a Pipe (it snaps within ≈10 px).",
  missedNode:
    "That click was not on a Node: click on a dead-end Junction (it snaps within ≈10 px).",
  newPipe: "New Pipe",
  newNode: "New Node",
  nodeType: "Node type",
  dismiss: "Dismiss",
  reload: "Reload feature",
  save: "Save",
  cancel: "Cancel",
  discard: "Discard changes?",
  unsaved: "Your unsaved input:",
} as const;
