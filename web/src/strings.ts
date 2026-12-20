/** Every user-facing string, used by key so the UI can be translated later. */
export const strings = {
  appName: "PDAM Web GIS",
  login: {
    title: "Sign in",
    username: "Username",
    password: "Password",
    submit: "Sign in",
    failed: "Wrong username or password.",
    locked: "Too many failed sign-ins. Try again in 15 minutes.",
  },
  header: {
    logout: "Sign out",
  },
  roles: {
    admin: "Admin",
    editor: "Editor",
    viewer: "Viewer",
  },
  layers: {
    title: "Layers & legend",
    basemap: "Basemap",
    network: "Network layers",
    groups: {
      zones: "Zones",
      transmission: "Transmission Pipes",
      distribution: "Distribution Pipes",
      service: "Service Pipes",
      valves: "Valves",
      otherNodes: "Other Nodes",
      customers: "Customers",
    },
    /** Legend labels per short code (network.coded_values.short_code). */
    codes: {
      distribution: { P: "Primary", S: "Secondary", T: "Tertiary", L: "Pelayanan" },
      valves: { O: "Open", C: "Closed" },
      otherNodes: {
        J: "Junction",
        H: "Hydrant",
        M: "Bulk Meter",
        P: "Pump",
        R: "Reservoir",
        S: "Source",
      },
      customers: { A: "Active", T: "Temporarily Closed", D: "Disconnected" },
    } as Partial<Record<string, Record<string, string>>>,
  },
  basemaps: {
    osm: "OpenStreetMap",
    esri: "Esri World Imagery",
    none: "None",
  },
} as const;
