"""Construction, readiness, and shutdown for the durable job worker."""
import asyncio
import logging
import math
import os
import socket
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

from langgraph.checkpoint.redis.aio import AsyncRedisSaver

from src.orchestration.ledger import SurrealLedgerRepository, set_event_publisher
from src.orchestration.redis_queue import REDIS_CLIENT_OPTIONS, RedisStreamJobQueue

logger = logging.getLogger("mensetsu.worker")


class WorkerLifecycleMixin:
    if TYPE_CHECKING:
        def __getattr__(self, name: str) -> Any: ...
    def __init__(
        self,
        worker_id: Optional[str] = None,
        max_concurrent_jobs: int = 3,
        redis_url: Optional[str] = None,
        max_attempts: int = 3,
        heartbeat_interval_s: Optional[float] = None,
        lease_ttl_s: Optional[float] = None,
        min_idle_time_ms: Optional[int] = None,
    ):
        """Configure identity, concurrency, queue, ledger, and lease timing.

        Lease TTL defaults to four heartbeats (minimum 30 s) so a dropped
        worker is reclaimed in bounded time. The minimum stream idle time
        required to reclaim a message is derived from the lease plus one
        heartbeat; an explicit value may raise but not lower that floor.

        Args:
            worker_id: Unique worker name; defaults to ``hostname-pid``.
            max_concurrent_jobs: Maximum in-flight jobs (semaphore size).
            redis_url: Redis connection URL.
            max_attempts: Retry attempts per task.
            heartbeat_interval_s: Lease renewal period; defaults to
                ``LEASE_HEARTBEAT_INTERVAL_S`` or 5 s.
            lease_ttl_s: Lease lifetime; defaults to four heartbeat intervals
                with a 30 s floor.
            min_idle_time_ms: Minimum stream idle time before reclaim;
                defaults to ``(lease_ttl + heartbeat)`` seconds in ms.

        Raises:
            ValueError: If ``min_idle_time_ms`` is a bool or cannot be parsed,
                or is below the required floor.
        """
        self.worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}"
        self.max_concurrent_jobs = max_concurrent_jobs
        self.max_attempts = max_attempts
        self.redis_url = redis_url or os.environ.get("REDIS_URL", "redis://127.0.0.1:16379")
        self.heartbeat_interval_s = (
            heartbeat_interval_s
            if heartbeat_interval_s is not None
            else float(os.environ.get("WORKER_HEARTBEAT_INTERVAL_S", "5.0"))
        )
        self.lease_ttl_s = (
            lease_ttl_s
            if lease_ttl_s is not None
            else float(os.environ.get("WORKER_LEASE_TTL_S", "20.0"))
        )
        raw_min_idle = (
            min_idle_time_ms
            if min_idle_time_ms is not None
            else os.environ.get("WORKER_MIN_IDLE_TIME_MS")
        )
        required_min_idle_time_ms = math.ceil(
            (self.lease_ttl_s + self.heartbeat_interval_s) * 1000
        )
        if isinstance(raw_min_idle, bool):
            raise ValueError("min_idle_time_ms must be an integer number of milliseconds.")
        if raw_min_idle is None:
            self.min_idle_time_ms = required_min_idle_time_ms
        else:
            try:
                parsed_min_idle = int(raw_min_idle)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "min_idle_time_ms must be an integer number of milliseconds."
                ) from exc
            if parsed_min_idle < required_min_idle_time_ms:
                raise ValueError(
                    "min_idle_time_ms must be at least lease_ttl_s plus "
                    f"heartbeat_interval_s ({required_min_idle_time_ms} ms)."
                )
            self.min_idle_time_ms = parsed_min_idle
        self.running = False
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)
        self.queue = RedisStreamJobQueue(redis_url=self.redis_url)
        self.ledger = SurrealLedgerRepository()
        self._saver: Optional[AsyncRedisSaver] = None
        self._in_flight_tasks: set[asyncio.Task] = set()
        self._readiness_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Connect the queue, set up durable checkpointing, and start readiness.

        Registers the queue as the event publisher so ledger events reach
        stream consumers, probes Redis, initializes the async checkpoint
        saver, and launches the background readiness loop.

        Raises:
            Exception: Propagates Redis/checkpointer initialization failures
                so the worker does not start half-configured.
        """

        client = await self.queue.get_client()
        await client.ping()
        await self.ledger.db.execute_query("INFO FOR DB;")
        set_event_publisher(self.queue.publish_event)
        checkpoint_ttl_min = int(os.environ.get("CHECKPOINT_TTL_MINUTES", str(7 * 24 * 60)))
        saver_ttl = {"default_ttl": checkpoint_ttl_min, "refresh_on_read": True}
        self._saver = AsyncRedisSaver(
            redis_url=self.redis_url, ttl=saver_ttl, connection_args=dict(REDIS_CLIENT_OPTIONS)
        )
        await self._saver.asetup()
        await self._saver.aset_client_info()
        self.running = True

        alive_key = f"mensetsu:worker:{self.worker_id}:alive"
        await client.set(alive_key, datetime.now(timezone.utc).isoformat(), ex=3)

        async def readiness_loop():
            """Refresh this worker's ``alive`` key every second until stopped.

            The key carries a three-second TTL, so an operator can detect a
            crashed or wedged worker; refresh failures are logged at debug
            level and do not stop the loop.
            """
            while self.running:
                await asyncio.sleep(1.0)
                try:
                    c = await self.queue.get_client()
                    await c.set(alive_key, datetime.now(timezone.utc).isoformat(), ex=3)
                except Exception as re:
                    logger.debug(f"Readiness signal refresh error: {re}")

        self._readiness_task = asyncio.create_task(readiness_loop())

    async def start(self) -> None:
        """Initialize dependencies and run the claim loop until stopped.

        Marks the worker running before entering :meth:`_claim_loop`; the
        coroutine returns when the loop observes a graceful stop.
        """

        await self.initialize()
        self.running = True
        logger.info(
            f"DurableJobWorker [{self.worker_id}] started with max_concurrency={self.max_concurrent_jobs}"
        )
        await self._claim_loop()

    async def stop(self) -> None:
        """Signal shutdown, drain in-flight jobs, and close resources.

        Cancels the readiness task, waits for tracked executions to finish,
        and releases the queue client. Safe to call more than once.
        """

        logger.info(f"Stopping worker [{self.worker_id}]...")
        self.running = False
        if self._readiness_task:
            self._readiness_task.cancel()
        try:
            c = await self.queue.get_client()
            await c.delete(f"mensetsu:worker:{self.worker_id}:alive")
        except Exception:
            pass
        if self._in_flight_tasks:
            logger.info(f"Draining {len(self._in_flight_tasks)} in-flight tasks...")
            await asyncio.wait(self._in_flight_tasks, timeout=15.0)
        await self.queue.close()
        self._saver = None
        logger.info(f"Worker [{self.worker_id}] stopped cleanly.")
