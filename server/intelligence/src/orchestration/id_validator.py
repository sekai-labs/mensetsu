import re

ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")


def validate_id(record_id: str, field_name: str = "id") -> str:
    """Normalize a SurrealDB record id and reject unsafe characters.

    Accepts either a bare id or a ``table:id`` reference; only the id
    component after the final colon is validated, so the table prefix and
    backtick quoting are discarded. The result is safe to interpolate into
    SurrealDB statements that do not support bound identifiers.

    Args:
        record_id: Raw record id or ``table:id`` reference.
        field_name: Logical field name used in the error message.

    Returns:
        The stripped id component that matches ``^[A-Za-z0-9_-]+$``.

    Raises:
        ValueError: If the normalized id contains characters outside the
            allowed set, which would otherwise enable query injection.
    """
    clean = record_id.split(":")[-1].replace("`", "").strip()
    if not ID_PATTERN.match(clean):
        raise ValueError(f"Invalid {field_name} '{record_id}': must match ^[A-Za-z0-9_\\-]+$")
    return clean
