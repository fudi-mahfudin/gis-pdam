import { useState } from "react";
import type { MovedCustomer } from "../api/client";
import type { DockTab } from "../dock/ResultsDock";
import { useLoaded } from "../feature/useLoaded";
import { strings } from "../strings";
import { pipeCustomers } from "./customerApi";
import { movedCustomersTab, showCustomersTab, type GoTo } from "./customerTabs";
import { offersMoveCustomers, type CustomerFix, type Rejection } from "./rejection";

const text = strings.customers;

interface Props {
  rejection: Rejection | null;
  moveCustomers: (fix: CustomerFix) => Promise<MovedCustomer[] | null>;
  openTab: (tab: DockTab) => void;
  goTo: GoTo;
}

function FixButtons({
  pipeId,
  fix,
  moveCustomers,
  openTab,
  goTo,
}: Omit<Props, "rejection"> & {
  pipeId: number;
  fix: CustomerFix | undefined;
}) {
  const [moving, setMoving] = useState(false);
  const loaded = useLoaded(`pipe-customers/${String(pipeId)}`, () => pipeCustomers(pipeId));
  if (loaded.state !== "done") return null;
  const customers = loaded.value;
  return (
    <span className="fix-actions">
      <button
        type="button"
        onClick={() => {
          openTab(showCustomersTab(pipeId, customers, goTo));
        }}
      >
        {text.showCustomers(customers.length)}
      </button>
      {fix && (
        <button
          type="button"
          disabled={moving}
          onClick={() => {
            setMoving(true);
            void moveCustomers(fix).then((moved) => {
              setMoving(false);
              if (moved) openTab(movedCustomersTab(moved, goTo));
            });
          }}
        >
          {moving ? text.moving : text.moveCustomers(customers.length)}
        </button>
      )}
    </span>
  );
}

/**
 * The banner's fix actions for a Pipe that still has Customers (ui.md § Rejection banner):
 * **Show Customers (n)** opens them in the dock, and **Move n Customers to nearest Pipe and
 * retry** has `db/` move them and retries the rejected write, then opens *Moved Customers (n)*.
 */
export function CustomerFixes({ rejection, ...props }: Props) {
  if (!rejection || !offersMoveCustomers(rejection.rule)) return null;
  const pipeId = rejection.fix?.pipeId ?? rejection.featureIds[0];
  if (pipeId === undefined) return null;
  return <FixButtons key={pipeId} pipeId={pipeId} fix={rejection.fix} {...props} />;
}
