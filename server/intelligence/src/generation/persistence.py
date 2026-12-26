import logging
from typing import Any

from src.db.client import SurrealDirectClient

logger = logging.getLogger("mensetsu.activities.persistence")




async def persist_record(
    db_client: SurrealDirectClient, table: str, record_id: str, fields: dict[str, Any]
) -> None:
    """Upsert a normalized record into SurrealDB with typed field coercion.

    Strips the table prefix and backticks from the id, embeds the table name
    (already validated by callers) in the statement, and binds all values.
    ``workspace_id``/``source_id`` become record links, known timestamp keys
    are cast with ``type::datetime`` when their values are strings, and every
    other field is assigned from a bound parameter.

    Args:
        db_client: Connected SurrealDB client.
        table: Target table name; must be a trusted identifier.
        record_id: Record id, optionally prefixed with ``table:``.
        fields: Column values to set on the upserted record.

    Raises:
        Exception: Propagates any driver/query failure after logging it, so
            callers can retry the enclosing activity.
    """
    clean_rec_id = str(record_id).replace(f"{table}:", "").replace("`", "").strip()
    field_assignments = []
    vars_payload: dict[str, Any] = {"rec_id": clean_rec_id}
    for k, v in fields.items():
        if k == "workspace_id":
            clean_ws = str(v).replace("workspace:", "").replace("`", "").strip()
            field_assignments.append("workspace_id = type::record('workspace', $clean_ws)")
            vars_payload["clean_ws"] = clean_ws
        elif k == "source_id":
            clean_src = str(v).replace("source:", "").replace("`", "").strip()
            field_assignments.append("source_id = type::record('source', $clean_src)")
            vars_payload["clean_src"] = clean_src
        elif k == "learning_unit_id":
            clean_lu = str(v).replace("learning_unit:", "").replace("`", "").strip()
            field_assignments.append("learning_unit_id = type::record('learning_unit', $clean_lu)")
            vars_payload["clean_lu"] = clean_lu
        elif k in [
            "timestamp",
            "created_at",
            "updated_at",
            "completed_at",
            "started_at",
            "retrieved_at",
        ] and isinstance(v, str):
            field_assignments.append(f"{k} = type::datetime(${k})")
            vars_payload[k] = v
        else:
            field_assignments.append(f"{k} = ${k}")
            vars_payload[k] = v
    set_clause = ",\n        ".join(field_assignments)
    query = f"\n    UPSERT type::record('{table}', $rec_id) SET\n        {set_clause};\n    "
    try:
        await db_client.execute_query(query, vars=vars_payload)
    except Exception as e:
        logger.error(f"SurrealDB persistence error on {table}:{clean_rec_id}: {e}")
        raise
