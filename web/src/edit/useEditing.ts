import type { Map as MapLibreMap } from "maplibre-gl";
import { useEffect, useRef, useState, type RefObject } from "react";
import type { Selection } from "../map/selection";
import type { Tool } from "./drawing";
import type { WriteResult } from "./editApi";
import { EditSession, type SessionEvents, type ToolSettings } from "./editSession";
import type { Rejection } from "./rejection";

export type { ToolSettings } from "./editSession";

export interface Editing {
  tool: Tool | null;
  setTool: (tool: Tool | null) => void;
  rejection: Rejection | null;
  dismiss: () => void;
  /** Reload the feature, the snapping data and the network tiles (after another editor's
   * change); a rejected save's input stays in the banner. */
  reload: () => void;
  /** Apply a write the form made; resolves to whether it succeeded. */
  submit: (result: Promise<WriteResult>, unsaved?: string) => Promise<boolean>;
  /** Bumped by every applied change set and reload: the shown feature is fetched again. */
  revision: number;
  /** The last Place Node click was on nothing it can go on. */
  missed: boolean;
  zoomedOut: boolean;
}

/** The `EditSession` on `map` while `on`; `events` may change between renders. */
function useSession(
  map: MapLibreMap | null,
  on: boolean,
  settingsRef: RefObject<ToolSettings>,
  events: SessionEvents,
): RefObject<EditSession | null> {
  const sessionRef = useRef<EditSession | null>(null);
  const eventsRef = useRef(events);
  useEffect(() => {
    eventsRef.current = events;
  });
  useEffect(() => {
    if (!map || !on) return;
    const session = new EditSession(map, () => settingsRef.current, {
      onRejection: (rejection) => {
        eventsRef.current.onRejection(rejection);
      },
      onMissed: (missed) => {
        eventsRef.current.onMissed(missed);
      },
      onZoomedOut: (zoomedOut) => {
        eventsRef.current.onZoomedOut(zoomedOut);
      },
      onSelect: (selection) => {
        eventsRef.current.onSelect(selection);
      },
    });
    sessionRef.current = session;
    return () => {
      session.destroy();
      sessionRef.current = null;
    };
  }, [map, on, settingsRef]);
  return sessionRef;
}

/** Edit Mode on `map` while `on`: an `EditSession`, and its state for the screen. */
export function useEditing(
  map: MapLibreMap | null,
  on: boolean,
  settingsRef: RefObject<ToolSettings>,
  onSelect: (selection: Selection | null) => void,
): Editing {
  const [tool, setTool] = useState<Tool | null>(null);
  const [rejection, setRejection] = useState<Rejection | null>(null);
  const [missed, setMissed] = useState(false);
  const [zoomedOut, setZoomedOut] = useState(false);
  const [revision, setRevision] = useState(0);
  const sessionRef = useSession(map, on, settingsRef, {
    onRejection: setRejection,
    onMissed: setMissed,
    onZoomedOut: setZoomedOut,
    onSelect: (selection) => {
      setRevision((r) => r + 1);
      onSelect(selection);
    },
  });

  useEffect(() => {
    sessionRef.current?.setTool(on ? tool : null);
  }, [on, tool, sessionRef]);

  return {
    tool: on ? tool : null,
    setTool,
    rejection,
    dismiss: () => {
      setRejection(null);
    },
    reload: () => {
      sessionRef.current?.reload();
      setRevision((r) => r + 1);
      // ui.md § Rejection banner: the unsaved input stays visible so it can be copied.
      setRejection((shown) => (shown?.unsaved ? { ...shown, reloaded: true } : null));
    },
    submit: (result, unsaved) =>
      sessionRef.current ? sessionRef.current.write(result, unsaved) : Promise.resolve(false),
    revision,
    missed,
    zoomedOut,
  };
}
