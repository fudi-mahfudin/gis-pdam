import { describe, expect, it } from "vitest";
import { closeTab, EMPTY_DOCK, openTab, type DockTab } from "./dock";

function tab(id: string, title = id): DockTab {
  return { id, title, columns: ["A"], rows: [] };
}

describe("the results dock", () => {
  it("opens to mid height on a result, with the new tab active", () => {
    const dock = openTab(EMPTY_DOCK, tab("search"));

    expect(dock.height).toBe("mid");
    expect(dock.active).toBe("search");
    expect(dock.tabs.map((t) => t.id)).toEqual(["search"]);
  });

  it("replaces a tab of the same id in place and keeps a tall dock tall", () => {
    let dock = openTab(openTab(EMPTY_DOCK, tab("search", "old")), tab("report"));
    dock = { ...dock, height: "tall" };

    dock = openTab(dock, tab("search", "new"));

    expect(dock.tabs.map((t) => t.title)).toEqual(["new", "report"]);
    expect(dock.active).toBe("search");
    expect(dock.height).toBe("tall");
  });

  it("closing the active tab activates a neighbour, and closing the last collapses it", () => {
    const dock = openTab(openTab(EMPTY_DOCK, tab("a")), tab("b"));

    const one = closeTab(dock, "b");
    expect(one.active).toBe("a");
    const none = closeTab(one, "a");
    expect(none).toEqual(EMPTY_DOCK);
  });
});
