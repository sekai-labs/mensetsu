import hmac
import os
from typing import Callable

import grpc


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

    Uses :func:`hmac.compare_digest` to avoid timing leaks. A missing
    configuration is treated as an authentication failure rather than an
    error, so callers can answer with ``UNAUTHENTICATED``.

    Args:
        token_str: Raw ``Authorization`` metadata value (``"Bearer ..."``).

    Returns:
        True only when the scheme is bearer (case-insensitive) and the token
        matches the configured internal token exactly.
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
    def __init__(self, exempt_methods: set[str] | None = None):
        """Configure which fully-qualified gRPC methods skip authentication.

        Args:
            exempt_methods: Method paths to allow without a token; defaults to
                the two standard health RPCs so probes work unauthenticated.
        """
        self.exempt_methods = exempt_methods or {
            "/grpc.health.v1.Health/Check",
            "/grpc.health.v1.Health/Watch",
        }

    async def intercept_service(
        self,
        continuation: Callable[[grpc.HandlerCallDetails], grpc.RpcMethodHandler],
        handler_call_details: grpc.HandlerCallDetails,
    ) -> grpc.RpcMethodHandler:
        """Reject unauthenticated calls, preserving each RPC's streaming shape.

        Exempt methods pass straight through. Otherwise the handler is built
        first and, when the bearer token is missing or invalid, replaced with
        a stub that aborts with ``UNAUTHENTICATED`` using the same
        serializers/deserializers as the real method so the client sees a
        normal status instead of a protocol error.

        Args:
            continuation: Callable producing the real handler.
            handler_call_details: Invocation metadata and method path.

        Returns:
            The original handler when authorized, an aborting handler when
            not, or ``None`` if no handler exists for the method.
        """
        method = handler_call_details.method
        if method in self.exempt_methods:
            return await continuation(handler_call_details)

        handler = await continuation(handler_call_details)
        if handler is None:
            return None

        metadata = dict(handler_call_details.invocation_metadata or ())
        auth_header = metadata.get("authorization")

        if not validate_token(auth_header):
            if handler.request_streaming and handler.response_streaming:

                async def abort_stream_stream(request_iterator, context):
                    """Abort an unauthenticated bidirectional-stream RPC.

                    Args:
                        request_iterator: Incoming request stream (unused).
                        context: gRPC context used to return the status.

                    Raises:
                        grpc.aio.AbortError: Always, via ``context.abort`` with
                            ``UNAUTHENTICATED``.
                    """
                    await context.abort(
                        grpc.StatusCode.UNAUTHENTICATED,
                        "Missing or invalid internal authorization token",
                    )

                return grpc.stream_stream_rpc_method_handler(
                    abort_stream_stream,
                    request_deserializer=handler.request_deserializer,
                    response_serializer=handler.response_serializer,
                )
            elif handler.request_streaming and not handler.response_streaming:

                async def abort_stream_unary(request_iterator, context):
                    """Abort an unauthenticated client-streaming RPC.

                    Args:
                        request_iterator: Incoming request stream (unused).
                        context: gRPC context used to return the status.

                    Raises:
                        grpc.aio.AbortError: Always, via ``context.abort`` with
                            ``UNAUTHENTICATED``.
                    """
                    await context.abort(
                        grpc.StatusCode.UNAUTHENTICATED,
                        "Missing or invalid internal authorization token",
                    )

                return grpc.stream_unary_rpc_method_handler(
                    abort_stream_unary,
                    request_deserializer=handler.request_deserializer,
                    response_serializer=handler.response_serializer,
                )
            elif not handler.request_streaming and handler.response_streaming:

                async def abort_unary_stream(request, context):
                    """Abort an unauthenticated server-streaming RPC.

                    Args:
                        request: Incoming request message (unused).
                        context: gRPC context used to return the status.

                    Raises:
                        grpc.aio.AbortError: Always, via ``context.abort`` with
                            ``UNAUTHENTICATED``.
                    """
                    await context.abort(
                        grpc.StatusCode.UNAUTHENTICATED,
                        "Missing or invalid internal authorization token",
                    )

                return grpc.unary_stream_rpc_method_handler(
                    abort_unary_stream,
                    request_deserializer=handler.request_deserializer,
                    response_serializer=handler.response_serializer,
                )
            else:

                async def abort_unary_unary(request, context):
                    """Abort an unauthenticated unary RPC.

                    Args:
                        request: Incoming request message (unused).
                        context: gRPC context used to return the status.

                    Raises:
                        grpc.aio.AbortError: Always, via ``context.abort`` with
                            ``UNAUTHENTICATED``.
                    """
                    await context.abort(
                        grpc.StatusCode.UNAUTHENTICATED,
                        "Missing or invalid internal authorization token",
                    )

                return grpc.unary_unary_rpc_method_handler(
                    abort_unary_unary,
                    request_deserializer=handler.request_deserializer,
                    response_serializer=handler.response_serializer,
                )

        return handler
