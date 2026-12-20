-- migrate:up
-- Code review T5, T6, T8: logic api/ held in its own SQL moves into db/ (ADR 0003), so QGIS
-- reaches it too and api/ only calls functions: the move-to-nearest fix with its retry, the
-- Search results and Validation export rows, and the export_log write.

-- T5: the rejection banner's "Move n Customers to nearest Pipe and retry" as one call.
CREATE FUNCTION network.move_customers_and_retry(pipe_id bigint, retry jsonb) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    moved jsonb;
    retried jsonb;
BEGIN
    moved := network.move_customers_to_nearest(pipe_id);
    IF retry ->> 'operation' = 'deletePipe' THEN
        retried := network.delete_pipe(pipe_id, (retry ->> 'version')::integer);
    ELSIF retry ->> 'operation' = 'updatePipe' THEN
        retried := network.update_pipe(
            pipe_id, (retry ->> 'version')::integer, coalesce(retry -> 'attributes', '{}'), NULL
        );
    ELSE
        RAISE EXCEPTION 'unknown retry operation %', retry ->> 'operation';
    END IF;
    RETURN jsonb_build_object(
        'moved', moved -> 'moved', 'move', moved -> 'change_set', 'retry', retried
    );
END;
$$;

COMMENT ON FUNCTION network.move_customers_and_retry(bigint, jsonb) IS
'The fix for PIPE_HAS_CUSTOMERS / PIPE_HAS_ACTIVE_CUSTOMERS (ui.md § Rejection banner): every
Customer on Pipe `pipe_id` moves to its nearest eligible Pipe (network.move_customers_to_nearest),
then the rejected operation `retry` on that Pipe runs again, in the calling transaction (both or
neither). `retry` is {"operation": "deletePipe", "version": v} (network.delete_pipe) or
{"operation": "updatePipe", "version": v, "attributes": {...}} (network.update_pipe, the line
kept). Returns {moved, move, retry}: the moved Customers and the change sets of the move and of
the retry. Raises the rule codes of both: FEATURE_NOT_FOUND, NO_PIPE_NEARBY, STALE_VERSION,
INVALID_VALUE, PIPE_HAS_ACTIVE_CUSTOMERS, ...';

-- T6: the Search results tab's rows, in network.search() order.
CREATE FUNCTION network.search_rows(q text, result_limit integer) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT coalesce(jsonb_agg(to_jsonb(s) - 'n' ORDER BY s.n), '[]')
    FROM network.search(q, result_limit) WITH ORDINALITY
        AS s (layer, id, code, label, matched, matched_value, bbox, n);
$$;

COMMENT ON FUNCTION network.search_rows(text, integer) IS
'network.search(q, result_limit) as a jsonb array of {layer, id, code, label, matched,
matched_value, bbox}, best first: the Search results tab and its XLSX. Raises no rule codes.';

-- T6: the Validation (n) tab's rows, in network.validation_report() order.
CREATE FUNCTION network.validation_rows() RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT coalesce(jsonb_agg(
        jsonb_build_object(
            'check_code', v.check_code,
            'severity', v.severity,
            'layer', v.feature ->> 'layer',
            'code', v.feature ->> 'code',
            'message', v.message
        ) ORDER BY v.n
    ), '[]')
    FROM network.validation_report() WITH ORDINALITY
        AS v (check_code, severity, feature, message, n);
$$;

COMMENT ON FUNCTION network.validation_rows() IS
'network.validation_report() as a jsonb array of {check_code, severity, layer, code, message}
(the feature''s layer and Asset Code or Nomor Sambungan), in report order: the Validation tab''s
XLSX. Raises no rule codes.';

-- T8: one export_log row per export that produced a file (US-29).
CREATE FUNCTION network.log_export(
    actor text,
    kind text,
    layers text[],
    table_name text,
    format text,
    scope jsonb,
    filters jsonb,
    row_counts jsonb
) RETURNS jsonb
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    INSERT INTO network.export_log (
        actor, kind, layers, table_name, format, scope, filters, row_counts
    ) VALUES (
        log_export.actor, log_export.kind, log_export.layers, log_export.table_name,
        log_export.format, log_export.scope, log_export.filters, log_export.row_counts
    )
    RETURNING to_jsonb(export_log.*);
$$;

COMMENT ON FUNCTION network.log_export(text, text, text[], text, text, jsonb, jsonb, jsonb) IS
'Records one export in network.export_log (schema.md § Audit and logs): `actor`, `kind` header,
table or report, `layers` (header) or `table_name`, `format` gpkg or xlsx, `scope`, `filters`
and `row_counts`. Returns the row as jsonb. export_log is Admin-only: only the api''s role may
call this. Raises no rule codes (a malformed row fails the table''s CHECKs).';

REVOKE EXECUTE ON FUNCTION network.log_export(text, text, text[], text, text, jsonb, jsonb, jsonb)
FROM public;

-- migrate:down
DROP FUNCTION network.log_export(text, text, text[], text, text, jsonb, jsonb, jsonb);
DROP FUNCTION network.validation_rows();
DROP FUNCTION network.search_rows(text, integer);
DROP FUNCTION network.move_customers_and_retry(bigint, jsonb);
