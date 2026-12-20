import type { ComponentProps } from "react";
import type { MovedCustomer } from "../api/client";
import type { DockTab } from "../dock/ResultsDock";
import { CustomerFixes } from "../edit/CustomerFixes";
import type { GoTo } from "../edit/customerTabs";
import type { Tool } from "../edit/drawing";
import type { ReassignHint as Hint } from "../edit/editSession";
import { ReassignHint } from "../edit/ReassignHint";
import type { CustomerFix, Rejection } from "../edit/rejection";
import { RejectionBanner } from "../edit/RejectionBanner";
import { NetworkMap } from "./NetworkMap";

interface Props extends ComponentProps<typeof NetworkMap> {
  edit: {
    tool: Tool | null;
    rejection: Rejection | null;
    dismiss: () => void;
    reload: () => void;
    reassign: Hint | null;
    doReassign: () => void;
    dismissReassign: () => void;
    moveCustomers: (fix: CustomerFix) => Promise<MovedCustomer[] | null>;
  };
  /** Where the banner's fix actions open their dock tabs, and a tab row's click goes. */
  fixes: { openTab: (tab: DockTab) => void; goTo: GoTo };
}

function ignore(): void {
  // A click while a tool draws belongs to the tool, not to the selection.
}

/** The map with what floats over it: the rejection banner and the Reassign hint, top-centre
 * (ui.md § Layout). */
export function MapArea({ edit, fixes, onSelect, ...map }: Props) {
  return (
    <div className="map-area">
      <NetworkMap {...map} onSelect={edit.tool ? ignore : onSelect} />
      <RejectionBanner rejection={edit.rejection} onDismiss={edit.dismiss} onReload={edit.reload}>
        <CustomerFixes rejection={edit.rejection} moveCustomers={edit.moveCustomers} {...fixes} />
      </RejectionBanner>
      <ReassignHint
        hint={edit.reassign}
        onReassign={edit.doReassign}
        onDismiss={edit.dismissReassign}
      />
    </div>
  );
}
