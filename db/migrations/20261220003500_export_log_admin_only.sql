-- migrate:up
-- Code review S1: export_log is Admin-only (prd.md § Retention). The S2 default privileges
-- granted SELECT on every later network table to network_viewer and network_editor, so the DB
-- logins could read export_log (Customers' personal data, UU PDP 27/2022). Only the api's own
-- role reads and writes it (Django admin). No default privilege any more: a migration that
-- adds a table grants on it what the DB roles may do (schema.md § DB roles).

ALTER DEFAULT PRIVILEGES IN SCHEMA network
REVOKE SELECT ON TABLES FROM network_viewer, network_editor;

REVOKE ALL ON network.export_log FROM public, network_viewer, network_editor, network_loader;

-- migrate:down
GRANT SELECT ON network.export_log TO network_viewer, network_editor;

ALTER DEFAULT PRIVILEGES IN SCHEMA network
GRANT SELECT ON TABLES TO network_viewer, network_editor;
