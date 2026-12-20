# Model the network as typed Nodes and Pipes, with inline assets splitting Pipes

The network is stored as an explicit graph. Each Pipe has a required start Node and end Node. Valves, Hydrants, Bulk Meters, Pumps, Reservoirs and the Source are Nodes with a type, and a Junction is a Node with no asset. Valves, Bulk Meters and Pumps always sit **inline**: they connect exactly two Pipes, so placing one on a Pipe splits it. A tee is always a Junction, never a Valve. Pipes connect only through a shared Node.

We accept that editors split Pipes, and that one physical pipe run ends up as many records. In return, Valve Isolation and tracing read the topology directly and are never ambiguous: every Valve closes exactly one link, and every Pipe lies inside exactly one Isolation Segment. The DB enforces this (see ADR 0001), so external tools cannot break it either.

## Considered Options

- **Topology Nodes with assets attached by `node_id`**: rejected. A Valve at a tee is ambiguous unless it also records which Pipe it closes, and every asset needs two tables.
- **Assets on Pipes without splitting (Esri "Any-Vertex")**: the easiest option to edit. Rejected because analysis must split segments virtually on every run, and assets drift off their Pipe when its geometry is edited.
- **Connectivity derived from coincident coordinates at analysis time**: rejected. A gap of 1 cm silently disconnects the network, which contradicts DB-enforced integrity.
- **PostGIS Topology**: rejected. It forces pipes that cross to connect.

## Consequences

- The editor must split Pipes automatically when an inline asset or a tee is placed. When an editor removes a Junction that has exactly two matching Pipes, the two Pipes merge. Customers move to the nearest resulting Pipe in both cases.
- Pipe-length reports aggregate many short Pipes. Every Pipe still has its own Asset Code, so a field crew's notion of "one pipe" is not an entity in the model.
