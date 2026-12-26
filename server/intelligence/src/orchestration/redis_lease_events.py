import logging
import os
from typing import TYPE_CHECKING, Any, AsyncGenerator

logger = logging.getLogger("mensetsu.orchestration.redis_queue")
DEFAULT_STREAM_KEY = "mensetsu:jobs:stream"
DEFAULT_GROUP_NAME = "mensetsu-intelligence-workers"
DEFAULT_REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:16379")
CLAIM_BLOCK_MS = 2000
REDIS_CLIENT_OPTIONS: dict[str, Any] = {
    "socket_timeout": 10.0,
    "socket_connect_timeout": 5.0,
    "socket_keepalive": True,
    "health_check_interval": 30,
    "retry_on_timeout": True,
}


class RedisLeaseAndEventsMixin:
    if TYPE_CHECKING:
        stream_key: str
        group_name: str
        LUA_REFRESH_LEASE: str
        LUA_RELEASE_LEASE: str

        def __getattr__(self, name: str) -> Any: ...
    async def acquire_lease(self, run_id: str, lease_token: str, ttl_ms: int = 30000) -> bool:
        """Acquire a run's processing lease if no other holder owns it.

        Args:
            run_id: Id of the run to lock.
            lease_token: Unique token identifying this holder.
            ttl_ms: Lease lifetime in milliseconds.

        Returns:
            True when the lease was acquired, False when another holder has it.
        """
        client = await self.get_client()
        key = f"mensetsu:lease:{run_id}"
        res = await client.set(key, lease_token, px=ttl_ms, nx=True)
        return res is True or res == "OK"

    async def refresh_lease(self, run_id: str, lease_token: str, ttl_ms: int = 30000) -> bool:
        """Extend a lease only while the caller still owns it.

        Args:
            run_id: Id of the run whose lease is refreshed.
            lease_token: Token expected to be stored on the lease.
            ttl_ms: New lease lifetime in milliseconds.

        Returns:
            True when the token matched and the TTL was extended; False when
            the lease is missing or owned by another token.
        """
        client = await self.get_client()
        key = f"mensetsu:lease:{run_id}"
        res = await client.eval(self.LUA_REFRESH_LEASE, 1, key, lease_token, str(ttl_ms))
        return res == 1 or res is True

    LUA_RELEASE_LEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
else
    return 0
end
"""

    async def release_lease(self, run_id: str, lease_token: str) -> None:
        """Release a lease only if it is still owned by the caller.

        Args:
            run_id: Id of the run whose lease is released.
            lease_token: Token that must match the stored lease value.
        """
        client = await self.get_client()
        key = f"mensetsu:lease:{run_id}"
        await client.eval(self.LUA_RELEASE_LEASE, 1, key, lease_token)

    async def reset_stream_idle(self, worker_id: str, msg_id: str) -> None:
        """Reset a message's idle timer by claiming it with zero idle time.

        Failures are logged at debug level, as this is a best-effort hint for
        autoclaiming.

        Args:
            worker_id: Consumer to record as the current owner.
            msg_id: Stream message id whose idle time is reset.
        """
        client = await self.get_client()
        try:
            await client.xclaim(
                name=self.stream_key,
                groupname=self.group_name,
                consumername=worker_id,
                min_idle_time=0,
                message_ids=[msg_id],
                justid=True,
            )
        except Exception as e:
            logger.debug(f"Failed to reset stream idle for {msg_id}: {e}")

    async def set_lease_heartbeat(
        self, run_id: str, lease_token: str, ttl_seconds: int = 30
    ) -> None:
        """Write a lease heartbeat, overwriting the lease with a fresh TTL.

        Args:
            run_id: Id of the run whose lease is refreshed.
            lease_token: Token to store as the lease owner.
            ttl_seconds: Lease lifetime in seconds.
        """
        client = await self.get_client()
        key = f"mensetsu:lease:{run_id}"
        await client.set(key, lease_token, ex=ttl_seconds)

    async def verify_lease_token(self, run_id: str, lease_token: str) -> bool:
        """Check whether the caller currently owns a run's lease.

        Args:
            run_id: Id of the run to check.
            lease_token: Token expected to be stored on the lease.

        Returns:
            True when the stored value matches the token, else False.
        """
        client = await self.get_client()
        key = f"mensetsu:lease:{run_id}"
        val = await client.get(key)
        return val == lease_token

    async def cancel_run(self, run_id: str) -> None:
        """Publish a cancellation request flag for a run.

        The flag expires after one day so stale requests do not persist.

        Args:
            run_id: Id of the run to cancel.
        """
        client = await self.get_client()
        key = f"mensetsu:cancel:{run_id}"
        await client.set(key, "1", ex=86400)

    async def is_cancel_requested(self, run_id: str) -> bool:
        """Check whether a cancellation flag exists for a run.

        Args:
            run_id: Id of the run to check.

        Returns:
            True when a cancellation has been requested.
        """
        client = await self.get_client()
        return await client.get(f"mensetsu:cancel:{run_id}") is not None

    async def clear_cancel_request(self, run_id: str) -> None:
        """Remove a run's cancellation flag.

        Args:
            run_id: Id of the run whose flag is cleared.
        """
        client = await self.get_client()
        await client.delete(f"mensetsu:cancel:{run_id}")

    async def publish_event(self, run_id: str, event_json: str) -> None:
        """Publish a serialized event to a run's live event channel.

        Args:
            run_id: Id of the run whose channel receives the event.
            event_json: Serialized event payload.
        """
        client = await self.get_client()
        channel = f"mensetsu:events:{run_id}"
        await client.publish(channel, event_json)

    async def subscribe_events(self, run_id: str) -> AsyncGenerator[str, None]:
        """Yield live events for a run until the consumer stops iterating.

        Subscribes to the run's pub/sub channel and polls with a short timeout;
        the subscription is always closed on exit.

        Args:
            run_id: Id of the run whose events are streamed.

        Yields:
            Serialized event payload strings as they arrive.
        """
        client = await self.get_client()
        pubsub = client.pubsub()
        channel = f"mensetsu:events:{run_id}"
        await pubsub.subscribe(channel)
        try:
            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg["type"] == "message":
                    yield msg["data"]
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.close()

    async def close(self) -> None:
        """Close the Redis client and allow a later reconnect.

        Safe to call when no client has been created.
        """
        if self.client:
            client_any: Any = self.client
            await client_any.aclose()
            self.client = None
