import type { Map as MapLibreMap } from "maplibre-gl";
import { useEffect, useRef, useState, type RefObject } from "react";
import type { MovedCustomer } from "../api/client";
import type { Selection } from "../map/selection";
import type { Tool } from "./drawing";
import type { WriteResult } from "./editApi";
import {
  EditSession,
  type ReassignHint,
  type SessionEvents,
  type ToolSettings,
  type WriteContext,
} from "./editSession";
import type { CustomerFix, Rejection } from "./rejection";
import { useAddCustomer } from "./useAddCustomer";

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
  submit: (result: Promise<WriteResult>, context?: WriteContext) => Promise<boolean>;
  /** The fix of a Pipe with Customers: move them and retry; the moved ones, or null. */
  moveCustomers: (fix: CustomerFix) => Promise<MovedCustomer[] | null>;
  /** Add Customer's new Customer. */
  adding: ReturnType<typeof useAddCustomer>;
  /** After a Customer moved: the nearer Pipe it may be reassigned to. */
  reassign: ReassignHint | null;
  doReassign: () => void;
  dismissReassign: () => void;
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
    // Each event goes to the latest render's handler.
    const forward: SessionEvents = {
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
      onAddCustomer: (point, pipe) => {
        eventsRef.current.onAddCustomer(point, pipe);
      },
      onReassign: (hint) => {
        eventsRef.current.onReassign(hint);
      },
    };
    const session = new EditSession(map, () => settingsRef.current, forward);
    sessionRef.current = session;
    return () => {
      session.destroy();
      sessionRef.current = null;
    };
  }, [map, on, settingsRef]);
  return sessionRef;
}

/** Add Customer while `tool` is it: the new Customer's meter is marked on the map, and the
 * draft goes when the tool does. */
function useAddingOnMap(
  sessionRef: RefObject<EditSession | null>,
  tool: Tool | null,
  adding: ReturnType<typeof useAddCustomer>,
): void {
  const { clear } = adding;
  const point = adding.draft?.point ?? null;
  useEffect(() => {
    sessionRef.current?.markNewCustomer(tool === "add-customer" ? point : null);
  }, [sessionRef, tool, point]);
  useEffect(() => {
    if (tool !== "add-customer") clear();
  }, [tool, clear]);
}

/** Edit Mode's state that the session's events set. */
function useEditState() {
  const [rejection, setRejection] = useState<Rejection | null>(null);
  const [missed, setMissed] = useState(false);
  const [zoomedOut, setZoomedOut] = useState(false);
  const [revision, setRevision] = useState(0);
  const [reassign, setReassign] = useState<ReassignHint | null>(null);
  return {
    ...{ rejection, setRejection, missed, setMissed, zoomedOut, setZoomedOut },
    ...{ revision, setRevision, reassign, setReassign },
  };
}

/** Edit Mode on `map` while `on`: an `EditSession`, and its state for the screen. */
export function useEditing(
  map: MapLibreMap | null,
  on: boolean,
  settingsRef: RefObject<ToolSettings>,
  onSelect: (selection: Selection | null) => void,
): Editing {
  const [tool, setTool] = useState<Tool | null>(null);
  const { setRejection, setMissed, setZoomedOut, setRevision, setReassign, ...state } =
    useEditState();
  const shownTool = on ? tool : null;
  const adding = useAddCustomer();
  const sessionRef = useSession(map, on, settingsRef, {
    onRejection: setRejection,
    onMissed: setMissed,
    onZoomedOut: setZoomedOut,
    onSelect: (selection) => {
      setRevision((r) => r + 1);
      onSelect(selection);
    },
    onAddCustomer: adding.onClick,
    onReassign: setReassign,
  });
  useAddingOnMap(sessionRef, shownTool, adding);
  useEffect(() => {
    sessionRef.current?.setTool(shownTool);
  }, [shownTool, sessionRef]);

  return {
    ...state,
    tool: shownTool,
    setTool,
    dismiss: () => {
      setRejection(null);
    },
    reload: () => {
      sessionRef.current?.reload();
      setRevision((r) => r + 1);
      // ui.md § Rejection banner: the unsaved input stays visible so it can be copied.
      setRejection((shown) => (shown?.unsaved ? { ...shown, reloaded: true } : null));
    },
    submit: (result, context) =>
      sessionRef.current ? sessionRef.current.write(result, context) : Promise.resolve(false),
    moveCustomers: (fix) => sessionRef.current?.moveCustomers(fix) ?? Promise.resolve(null),
    adding,
    doReassign: () => void sessionRef.current?.reassign(),
    dismissReassign: () => {
      setReassign(null);
    },
  };
}
