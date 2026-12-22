"""Cooperative lease checks shared by orchestration nodes."""

DEFAULT_LEASE_LOST_MESSAGE = "Lease lost: cooperative abort at node boundary."


def check_lease(message: str = DEFAULT_LEASE_LOST_MESSAGE) -> None:
    """Abort the current node if its worker lease has been revoked.

    Reads the context-local lease-lost event published by the agent runtime
    and raises at a node boundary so a worker that lost ownership stops
    before mutating shared state. A no-op when the event is unset or clear.

    Args:
        message: Error text used when the lease is found to be lost.

    Raises:
        RuntimeError: If the lease-lost event for the current context is set.
    """
    from src.agents.runtime import current_lost_lease_var

    lost_ev = current_lost_lease_var.get()
    if lost_ev and lost_ev.is_set():
        raise RuntimeError(message)
