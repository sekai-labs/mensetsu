"""State reducer helpers for LangGraph workflow states."""
from typing import Any


def merge_completed(a: list[str], b: list[str]) -> list[str]:
    """Merge two completed-step lists while preserving first-seen order.

    Used as a LangGraph reducer, so either side may be ``None`` at runtime;
    duplicates are removed with the earlier occurrence winning.

    Args:
        a: Existing completed step identifiers.
        b: Newly completed step identifiers.

    Returns:
        Deduplicated identifiers in the order encountered across ``a`` then ``b``.
    """
    return list(dict.fromkeys((a or []) + (b or [])))


def merge_results(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Merge partial result maps where ``None`` values mean deletion.

    Reducer for LangGraph state: keys in ``b`` overwrite those in ``a``;
    a ``None`` value removes the key instead of storing ``None``.

    Args:
        a: Existing result mapping (may be ``None`` at runtime).
        b: Updates to apply, including explicit deletions.

    Returns:
        New mapping containing the merged entries; inputs are not mutated.
    """
    res = dict(a or {})
    for k, v in (b or {}).items():
        if v is None:
            res.pop(k, None)
        else:
            res[k] = v
    return res


def merge_dict(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Merge nested dictionaries one level deep, deleting on ``None``.

    When both sides hold a ``dict`` for a key the inner mappings are
    combined (``b`` wins on collisions); other values replace wholesale.
    A ``None`` in ``b`` removes the key.

    Args:
        a: Base mapping (may be ``None`` at runtime).
        b: Updates to apply.

    Returns:
        New merged mapping; neither input is mutated.
    """
    res = dict(a or {})
    for k, v in (b or {}).items():
        if v is None:
            res.pop(k, None)
        elif isinstance(v, dict) and isinstance(res.get(k), dict):
            res[k] = {**res[k], **v}
        else:
            res[k] = v
    return res
