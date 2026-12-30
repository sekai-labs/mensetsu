"""Internal service-to-service bearer-token authentication for server/tutor."""

from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from typing import Any

import grpc as _grpc_mod

grpc: Any = _grpc_mod


def get_internal_token() -> str:
    """Return the internal service token, refusing to operate without one.

    Returns:
        The trimmed ``INTERNAL_SERVICE_TOKEN`` value.

    Raises:
        RuntimeError: If the variable is unset or blank (fail-closed).
    """
    token = os.environ.get("INTERNAL_SERVICE_TOKEN")
    if not token or not token.strip():
        raise RuntimeError(
            "INTERNAL_SERVICE_TOKEN is unset or empty. Service refusing to start (fail-closed)."
        )
    return token.strip()


def validate_token(token_str: str | None) -> bool:
    """Check a bearer authorization header against the configured token.

    Args:
        token_str: Raw ``Authorization`` metadata value (``"Bearer ..."``).

    Returns:
        True only when the scheme is bearer and the token matches exactly.
    """
    if not token_str:
        return False
    try:
        expected_token = get_internal_token()
    except RuntimeError:
        return False
    parts = token_str.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    provided_token = parts[1].strip()
    return bool(provided_token and hmac.compare_digest(provided_token, expected_token))


class GrpcAuthInterceptor(grpc.aio.ServerInterceptor):
    """Reject unauthenticated gRPC calls except standard health probes."""

    def __init__(self, exempt_methods: set[str] | None = None):
        self.exempt_methods = exempt_methods or {
            "/grpc.health.v1.Health/Check",
            "/grpc.health.v1.Health/Watch",
        }

    async def intercept_service(
        self,
        continuation: Callable[[Any], Any],
        handler_call_details: Any,
    ) -> Any:
        """Wrap unauthenticated handlers with an UNAUTHENTICATED abort."""
        method = handler_call_details.method
        if method in self.exempt_methods:
            return await continuation(handler_call_details)

        handler = await continuation(handler_call_details)
        if handler is None:
            return None

        metadata = dict(handler_call_details.invocation_metadata or ())
        if validate_token(metadata.get("authorization")):
            return handler

        async def abort_unary(request_or_iterator: Any, context: Any) -> Any:
            """Abort the call with UNAUTHENTICATED."""
            await context.abort(
                grpc.StatusCode.UNAUTHENTICATED,
                "Missing or invalid internal authorization token",
            )

        if handler.request_streaming and handler.response_streaming:
            return grpc.stream_stream_rpc_method_handler(
                abort_unary,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )
        if handler.request_streaming and not handler.response_streaming:
            return grpc.stream_unary_rpc_method_handler(
                abort_unary,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )
        if not handler.request_streaming and handler.response_streaming:
            return grpc.unary_stream_rpc_method_handler(
                abort_unary,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )
        return grpc.unary_unary_rpc_method_handler(
            abort_unary,
            request_deserializer=handler.request_deserializer,
            response_serializer=handler.response_serializer,
        )
