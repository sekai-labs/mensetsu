import os


def get_internal_token() -> str:
    """Return the configured internal service token or fail closed.

    Read from ``INTERNAL_SERVICE_TOKEN`` at call time so restarts pick up
    rotated values. Surrounding whitespace is stripped before use.

    Returns:
        The non-empty token used to authenticate inter-service calls.

    Raises:
        RuntimeError: If the variable is unset or contains only whitespace;
            the service must not start without a token.
    """
    token = os.environ.get("INTERNAL_SERVICE_TOKEN")
    if not token or not token.strip():
        raise RuntimeError(
            "INTERNAL_SERVICE_TOKEN is unset or empty. Service refusing to start (fail-closed)."
        )
    return token.strip()
