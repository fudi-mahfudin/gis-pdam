/** The strings of Customer editing and the Customer fix actions (S9), part of `strings`. */
export const customers = {
  newCustomer: "New Customer",
  pipe: "Pipe",
  noPipe: "No eligible Pipe: use Pick on map",
  pickOnMap: "Pick on map",
  picking: "Click on a Pipe to attach the Customer to it.",
  clickAtMeter: "Click on the map at the Customer's meter.",
  nearestPipeIs: (code: string) => `Nearest Pipe is now ${code}`,
  reassign: "Reassign",
  showCustomers: (n: number) => `Show Customers (${String(n)})`,
  moveCustomers: (n: number) => `Move ${String(n)} Customers to nearest Pipe and retry`,
  moving: "Moving Customers…",
  showTab: (n: number) => `Show Customers (${String(n)})`,
  movedTab: (n: number) => `Moved Customers (${String(n)})`,
  columns: {
    fromPipe: "From Pipe",
    distance: "Distance (m)",
  },
} as const;
