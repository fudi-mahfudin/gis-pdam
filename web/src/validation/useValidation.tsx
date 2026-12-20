import { useState } from "react";
import type { Finding, Role } from "../api/client";
import { DataTable, type Column } from "../dock/DataTable";
import type { DockTab } from "../dock/ResultsDock";
import { strings } from "../strings";
import { fetchValidation } from "./fetchValidation";
import { checkName, mayValidate } from "./validation";

const text = strings.validation;

const COLUMNS: readonly Column<Finding>[] = [
  { header: text.columns.check, cell: (f) => checkName(f.check_code) },
  { header: text.columns.severity, cell: (f) => text.severities[f.severity] },
  {
    header: text.columns.feature,
    cell: (f) => `${text.layers[f.feature.layer]} ${f.feature.code}`,
  },
  { header: text.columns.message, cell: (f) => f.message },
];

/** Zooms the map to a reported feature and selects it. */
export type GoTo = (feature: Finding["feature"]) => void;

/**
 * Validate (ui.md § Validation) for a user with `role`: runs the Validation Report and opens
 * its *Validation (n)* dock tab with `openTab`; a row click hands its feature to `goTo`.
 * Null for a Viewer, who has no Validate.
 */
export function useValidation(role: Role, goTo: GoTo, openTab: (tab: DockTab) => void) {
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState(false);

  async function run() {
    setRunning(true);
    setFailed(false);
    const findings = await fetchValidation();
    setRunning(false);
    if (!findings) {
      setFailed(true);
      return;
    }
    openTab({
      id: "validation",
      title: text.tab(findings.length),
      exportTable: { table: "validation" },
      content: (
        <DataTable
          label={text.tab(findings.length)}
          columns={COLUMNS}
          rows={findings}
          rowKey={(f) => `${f.check_code}/${f.feature.layer}/${String(f.feature.id)}`}
          onRowClick={(f) => {
            goTo(f.feature);
          }}
        />
      ),
    });
  }

  return mayValidate(role) ? { running, failed, run: () => void run() } : null;
}
