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
  },
  basemaps: {
    osm: "OpenStreetMap",
    esri: "Esri World Imagery",
    none: "None",
  },
} as const;
