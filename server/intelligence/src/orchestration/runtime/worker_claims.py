"""Job claiming and lease acquisition for the durable job worker."""
import asyncio
import logging
import uuid
from typing import TYPE_CHECKING, Any

from src.orchestration.redis_queue import CLAIM_BLOCK_MS
from src.orchestration.runtime.worker_retry import (
    CLAIM_FAILURE_ESCALATION_THRESHOLD,
    TRANSIENT_CLAIM_ERRORS,
    claim_backoff_seconds,
)

logger = logging.getLogger("mensetsu.worker")


class ClaimLeaseMixin:
    if TYPE_CHECKING:
        def __getattr__(self, name: str) -> Any: ...
    async def _acquire_job_lease(self, run_id: str) -> tuple[str, int] | None:
        """Try to take the atomic per-run lease before executing a job.

        Uses a fresh random token so only one worker can hold the lease.

        Args:
            run_id: Workflow run the claimed job belongs to.

        Returns:
            ``(lease_token, ttl_ms)`` on success, or ``None`` when a live
            owner already holds the lease and the job must be left alone.
        """
        lease_token = str(uuid.uuid4())
        ttl_ms = int(self.lease_ttl_s * 1000)
        acquired = await self.queue.acquire_lease(run_id, lease_token, ttl_ms=ttl_ms)
        if not acquired:
            logger.warning(
                f"Worker [{self.worker_id}] failed to acquire atomic lease for run {run_id}. Live owner exists. Leaving message without executing."
            )
            return None
        return lease_token, ttl_ms

    async def _release_job_lease(self, run_id: str, lease_token: str) -> None:
        """Best-effort release of this worker's run lease.

        Release failures are swallowed because the lease also expires by TTL;
        they must not mask the job's own result or error.

        Args:
            run_id: Workflow run whose lease is released.
            lease_token: Token returned by :meth:`_acquire_job_lease`.
        """
        try:
            await self.queue.release_lease(run_id, lease_token)
        except Exception:
            pass

    async def _claim_loop(self) -> None:
        """Continuously claim jobs until the worker stops.

        Holds a semaphore slot per in-flight execution, spawning each claimed
        job as a tracked task. Transient Redis errors back off exponentially
        (escalating the log level after repeated failures); unexpected errors
        back off a fixed two seconds. An empty claim sleeps one second.
        """
        consecutive_claim_failures = 0
        while self.running:
            await self._semaphore.acquire()
            try:
                job_data = await self.queue.claim_job(
                    self.worker_id, block_ms=CLAIM_BLOCK_MS, min_idle_time=self.min_idle_time_ms
                )
                consecutive_claim_failures = 0
                if job_data:
                    task = asyncio.create_task(self._wrapped_execute(job_data))
                    self._in_flight_tasks.add(task)
                    task.add_done_callback(self._in_flight_tasks.discard)
                else:
                    self._semaphore.release()
                    await asyncio.sleep(1.0)
            except TRANSIENT_CLAIM_ERRORS as e:
                self._semaphore.release()
                consecutive_claim_failures += 1
                backoff_s = claim_backoff_seconds(consecutive_claim_failures)
                log = (
                    logger.error
                    if consecutive_claim_failures >= CLAIM_FAILURE_ESCALATION_THRESHOLD
                    else logger.warning
                )
                log(
                    f"Transient redis error in claim cycle ({e.__class__.__name__}: {e}); "
                    f"consecutive failures={consecutive_claim_failures}, retrying in {backoff_s:.0f}s"
                )
                await asyncio.sleep(backoff_s)
            except Exception as e:
                self._semaphore.release()
                logger.error(f"Error in claim cycle: {e}")
                await asyncio.sleep(2.0)
