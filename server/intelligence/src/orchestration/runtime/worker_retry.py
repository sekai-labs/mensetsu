"""Retry classification and claim backoff for the durable job worker."""
import asyncio

from redis import exceptions as redis_exceptions

from src.orchestration.ledger.base import is_write_conflict

RETRYABLE_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524, 529}
RETRYABLE_NAME_MARKERS = (
    "Timeout",
    "Connection",
    "RateLimit",
    "InternalServer",
    "APIConnectionError",
    "APITimeoutError",
    "ServiceUnavailable",
    "GatewayTimeout",
)

TRANSIENT_CLAIM_ERRORS = (
    redis_exceptions.TimeoutError,
    redis_exceptions.ConnectionError,
    asyncio.TimeoutError,
    TimeoutError,
    ConnectionError,
)
CLAIM_BACKOFF_MAX_S = 10.0
CLAIM_FAILURE_ESCALATION_THRESHOLD = 5


def is_retryable_error(err: BaseException) -> bool:
    """Classify an execution error as transient (safe to retry).

    Recognizes ledger write conflicts, asyncio/builtin timeout and connection
    errors, HTTP status codes on the error or its ``response`` (408/409/425/
    429/5xx and common CDN codes), provider error class names/messages, and
    any exception originating from the redis package.

    Args:
        err: Exception raised while claiming or executing a job.

    Returns:
        True when a retry may succeed; False for deterministic failures.
    """
    if is_write_conflict(err):
        return True
    if isinstance(err, (asyncio.TimeoutError, TimeoutError, ConnectionError)):
        return True
    status_code = getattr(err, "status_code", None)
    if status_code is None:
        status_code = getattr(getattr(err, "response", None), "status_code", None)
    if isinstance(status_code, int):
        return status_code in RETRYABLE_STATUS_CODES
    name = err.__class__.__name__
    text = str(err)
    if any(marker in name or marker in text for marker in RETRYABLE_NAME_MARKERS):
        return True
    if any(
        f"Error code: {code}" in text or f"status {code}" in text for code in RETRYABLE_STATUS_CODES
    ):
        return True
    return "redis" in getattr(err.__class__, "__module__", "")


def claim_backoff_seconds(consecutive_failures: int) -> float:
    """Compute exponential backoff before retrying a failed job claim.

    Starts at one second for the first failure and doubles each time,
    capped at :data:`CLAIM_BACKOFF_MAX_S` (10 seconds) to bound recovery
    latency during a broker outage.

    Args:
        consecutive_failures: Number of consecutive claim failures (>= 1).

    Returns:
        Delay in seconds.
    """
    return min(CLAIM_BACKOFF_MAX_S, float(2 ** (consecutive_failures - 1)))
