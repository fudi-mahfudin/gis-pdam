/** The Validation Report's strings, part of `strings` (src/strings.ts). */
export const validation = {
  button: "Validate",
  running: "Validating…",
  failed: "The Validation Report could not be run.",
  tab: (n: number) => `Validation (${String(n)})`,
  columns: { check: "Check", severity: "Severity", feature: "Feature", message: "Message" },
  severities: { Error: "Error", Warning: "Warning" },
  layers: { nodes: "Node", pipes: "Pipe", customers: "Customer" },
  /** The checks of schema.md § Validation Report checks, by check_code. */
  checks: {
    PIPE_CLASS_ADJACENCY: "Pipe Class adjacency",
    NO_ZONE: "Features with no Zone",
    PIPE_CROSSING: "Pipes crossing without a Node",
    CUSTOMER_FAR_FROM_PIPE: "Customers more than 50 m from their Pipe",
    UNSUPPLIED_PIPE: "In Service Pipes unreachable from the Source",
    OPEN_ZONE_BOUNDARY: "Open Zone boundary",
    NODE_WITHOUT_PIPES: "Nodes with no Pipes",
    MERGEABLE_JUNCTION: "Mergeable Junctions",
  } as Partial<Record<string, string>>,
} as const;
