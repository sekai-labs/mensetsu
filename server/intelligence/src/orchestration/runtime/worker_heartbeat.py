"""Heartbeat renewal and cancellation watching for the durable job worker."""
import asyncio
import logging
import time
from typing import TYPE_CHECKING, Any

logger = logging.getLogger("mensetsu.worker")


class HeartbeatMixin:
    if TYPE_CHECKING:
        def __getattr__(self, name: str) -> Any: ...
    async def _heartbeat_loop(
        self,
        run_id: str,
        msg_id: str,
        lease_token: str,
        ttl_ms: int,
        lost_lease_event: asyncio.Event,
    ) -> None:
        """Renew the run lease periodically until work ends or the lease is lost.

        One failed renewal is retried immediately; two failures, three
        consecutive exceptions, or reaching the TTL without a successful
        renewal sets ``lost_lease_event`` so execution halts. Each success
        also resets the stream idle time, keeping the message from being
        reclaimed by another worker.

        Args:
            run_id: Workflow run holding the lease.
            msg_id: Queue message id whose idle time is refreshed.
            lease_token: This worker's lease token.
            ttl_ms: Lease lifetime in milliseconds.
            lost_lease_event: Set when the worker must stop using the lease.
        """
        consecutive_exceptions = 0
        last_successful_renewal = time.monotonic()
        lease_ttl_seconds = ttl_ms / 1000.0

        while not lost_lease_event.is_set() and self.running:
            await asyncio.sleep(self.heartbeat_interval_s)
            if (time.monotonic() - last_successful_renewal) >= lease_ttl_seconds:
                logger.error(
                    f"Worker [{self.worker_id}] lease expired without renewal for run {run_id}. Halting work."
                )
                lost_lease_event.set()
                break

            try:
                renewed = await self.queue.refresh_lease(run_id, lease_token, ttl_ms=ttl_ms)
                if not renewed:
                    renewed = await self.queue.refresh_lease(run_id, lease_token, ttl_ms=ttl_ms)
                if not renewed:
                    logger.error(
                        f"Worker [{self.worker_id}] lost lease for run {run_id}. Halting work."
                    )
                    lost_lease_event.set()
                    break
                last_successful_renewal = time.monotonic()
                consecutive_exceptions = 0
                await self.queue.reset_stream_idle(self.worker_id, msg_id)
            except Exception as he:
                consecutive_exceptions += 1
                logger.warning(f"Heartbeat renewal error: {he}")
                if consecutive_exceptions >= 3:
                    logger.error(
                        f"Worker [{self.worker_id}] hit {consecutive_exceptions} heartbeat exceptions for run {run_id}. Halting work."
                    )
                    lost_lease_event.set()
                    break
                if (time.monotonic() - last_successful_renewal) >= lease_ttl_seconds:
                    lost_lease_event.set()
                    break

    async def _watch_cancellation(
        self, run_id: str, lost_lease_event: asyncio.Event
    ) -> str:
        """Poll for cancellation (or lease loss) while a job executes.

        Checks an optional queue-side cancellation flag each 200 ms and the
        ledger's run status at most once per second.

        Args:
            run_id: Workflow run being watched.
            lost_lease_event: Signals that the worker no longer owns the run.

        Returns:
            ``"lease_lost"`` if the lease event is set, ``"cancelled"`` if the
            run reached a cancelled status; otherwise loops until one occurs.
        """
        last_db_check = 0.0
        while True:
            if lost_lease_event.is_set():
                return "lease_lost"
            try:
                checker = getattr(self.queue, "is_cancel_requested", None)
                if checker is not None and await checker(run_id):
                    current = await self.ledger.get_workflow_run(run_id)
                    if current and current.status == "cancelled":
                        return "cancelled"
            except Exception as ce:
                logger.debug(f"Cancel signal check failed for {run_id}: {ce}")

            now = time.monotonic()
            if now - last_db_check >= 1.0:
                last_db_check = now
                try:
                    current = await self.ledger.get_workflow_run(run_id)
                    if current and current.status == "cancelled":
                        return "cancelled"
                except Exception as de:
                    logger.debug(f"Run status check failed for {run_id}: {de}")
            await asyncio.sleep(0.2)

    async def _close_cancelled_job(
        self, run_id: str, msg_id: str, lost_lease_event: asyncio.Event
    ) -> None:
        """Sweep a cancelled run's children and acknowledge its queue message.

        The sweep is attempted before acknowledgement so no child record is
        left open. If the lease is lost at any point, the message is left
        unacknowledged for another worker; sweep errors are logged but do not
        prevent the lease-guarded acknowledgement.

        Args:
            run_id: Cancelled run to close out.
            msg_id: Queue message to acknowledge.
            lost_lease_event: Signals that the worker no longer owns the run.
        """
        if lost_lease_event.is_set():
            logger.warning(f"Lease was lost while closing cancelled run {run_id}. Not acknowledging.")
            return
        try:
            await self.ledger.sweep_run_to_terminal(run_id, reason="run cancelled")
        except Exception as se:
            logger.error(f"Run-end sweep failed for cancelled run {run_id}: {se}")
        if lost_lease_event.is_set():
            logger.warning(
                f"Lease was lost after sweeping cancelled run {run_id}. Not acknowledging."
            )
            return
        await self.queue.ack_job(msg_id)
