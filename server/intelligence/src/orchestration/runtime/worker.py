"""Durable job worker composed from focused runtime mixins."""
import asyncio
import logging
import os
import signal

from src.orchestration.runtime.worker_claims import ClaimLeaseMixin
from src.orchestration.runtime.worker_heartbeat import HeartbeatMixin
from src.orchestration.runtime.worker_lifecycle import WorkerLifecycleMixin
from src.orchestration.runtime.worker_retry import (
    CLAIM_BACKOFF_MAX_S,
    CLAIM_FAILURE_ESCALATION_THRESHOLD,
    TRANSIENT_CLAIM_ERRORS,
    claim_backoff_seconds,
    is_retryable_error,
)
from src.orchestration.runtime.worker_run import STATIC_TASK_COUNT, WorkerRunMixin
from src.orchestration.static_workflow import build_static_workflow

__all__ = [
    "CLAIM_BACKOFF_MAX_S",
    "CLAIM_FAILURE_ESCALATION_THRESHOLD",
    "DurableJobWorker",
    "STATIC_TASK_COUNT",
    "TRANSIENT_CLAIM_ERRORS",
    "build_static_workflow",
    "claim_backoff_seconds",
    "is_retryable_error",
    "run_worker_cli",
]


class DurableJobWorker(
    WorkerRunMixin,
    HeartbeatMixin,
    ClaimLeaseMixin,
    WorkerLifecycleMixin,
):
    """Claim, execute, and acknowledge durable workflow jobs."""


def _require_llm_env() -> None:
    """Fail fast when the worker is missing the LLM endpoint credentials.

    Both ``LLM_OPENAI_BASE_URL`` and ``LLM_OPENAI_API_KEY`` must be present
    and non-empty; blank values are treated as unset.

    Raises:
        RuntimeError: Listing every missing variable, so a misconfigured
            worker exits instead of claiming jobs it cannot execute.
    """
    missing = [
        k
        for k in ("LLM_OPENAI_BASE_URL", "LLM_OPENAI_API_KEY")
        if not os.environ.get(k, "").strip()
    ]
    if missing:
        raise RuntimeError(
            f"{', '.join(missing)} unset or empty. Worker refusing to start (fail-closed)."
        )


async def run_worker_cli():
    """Configure logging, validate env, wire SIGINT/SIGTERM, and run the worker.

    The worker runs until :meth:`DurableJobWorker.stop` completes; signal
    handlers schedule a graceful stop. Platforms without
    ``loop.add_signal_handler`` (for example Windows) simply skip that step.

    Raises:
        RuntimeError: If required LLM environment variables are missing.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    _require_llm_env()
    worker = DurableJobWorker()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.create_task(worker.stop()))
        except NotImplementedError:
            pass

    await worker.start()


if __name__ == "__main__":
    asyncio.run(run_worker_cli())
