import logging
from typing import Any as _Any

import grpc as _grpc_mod
from src.db.client import SurrealDirectClient
from src.grpc.v1 import health_pb2, health_pb2_grpc
from src.orchestration.shared import job_queue

grpc: _Any = _grpc_mod

logger = logging.getLogger("mensetsu.grpc.health")


class HealthServicer(health_pb2_grpc.HealthServicer):
    async def Check(
        self,
        request: health_pb2.HealthCheckRequest,
        context: _Any,
    ) -> health_pb2.HealthCheckResponse:
        """Probe SurrealDB and Redis and report overall serving state.

        Each dependency is checked independently; a failure in one is logged
        and does not prevent checking the other. The RPC itself succeeds
        even when dependencies are down, reporting ``NOT_SERVING`` so
        orchestrators can distinguish unhealthy from unreachable.

        Args:
            request: gRPC health request (service name is ignored).
            context: gRPC servicer context.

        Returns:
            A response whose status is ``SERVING`` only when both SurrealDB
            answers ``INFO FOR DB`` and Redis responds to ``PING``.
        """
        surreal_ok = False
        redis_ok = False

        try:
            surreal_client = SurrealDirectClient()
            await surreal_client.execute_query("INFO FOR DB;")
            surreal_ok = True
        except Exception as e:
            logger.warning(f"Health check: SurrealDB error: {e}")

        try:
            client = await job_queue.get_client()
            await client.ping()
            redis_ok = True
        except Exception as e:
            logger.warning(f"Health check: Redis error: {e}")

        if surreal_ok and redis_ok:
            return health_pb2.HealthCheckResponse(
                status=health_pb2.HealthCheckResponse.ServingStatus.SERVING
            )
        return health_pb2.HealthCheckResponse(
            status=health_pb2.HealthCheckResponse.ServingStatus.NOT_SERVING
        )

    async def Watch(
        self,
        request: health_pb2.HealthCheckRequest,
        context: _Any,
    ):
        """Stream a single health status computed by :meth:`Check`.

        The implementation does not poll; it emits one response and ends the
        stream, matching the behaviour clients expect from a minimal watch.

        Args:
            request: gRPC health request.
            context: gRPC servicer context.

        Yields:
            One :class:`HealthCheckResponse` reflecting the current state.
        """
        resp = await self.Check(request, context)
        yield resp
