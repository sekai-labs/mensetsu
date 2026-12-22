import json
import logging
import os
import time
from typing import Any, AsyncGenerator, Optional

import redis.asyncio as aioredis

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


class RedisStreamJobQueue:
    def __init__(
        self,
        redis_url: str = DEFAULT_REDIS_URL,
        stream_key: str = DEFAULT_STREAM_KEY,
        group_name: str = DEFAULT_GROUP_NAME,
    ):
        """Configure the queue without connecting.

        The Redis client is created lazily by ``get_client`` so construction is
        safe without a running Redis instance.

        Args:
            redis_url: Redis connection URL.
            stream_key: Stream used for ready jobs.
            group_name: Consumer group shared by workers.
        """
        self.redis_url = redis_url
        self.stream_key = stream_key
        self.group_name = group_name
        self.client: Optional[aioredis.Redis] = None

    async def get_client(self) -> aioredis.Redis:
        """Return the shared Redis client, creating it on first use.

        On first creation the consumer group is ensured; an existing group
        (``BUSYGROUP``) is expected and silently accepted, while other setup
        errors are logged.

        Returns:
            The connected async Redis client.
        """
        if self.client is None:
            self.client = aioredis.from_url(
                self.redis_url, decode_responses=True, **REDIS_CLIENT_OPTIONS
            )

            try:
                await self.client.xgroup_create(
                    name=self.stream_key, groupname=self.group_name, id="$", mkstream=True
                )
            except Exception as e:
                if "BUSYGROUP" not in str(e):
                    logger.warning(f"Consumer group setup: {e}")
        return self.client

    IDEMPOTENT_ENQUEUE_LUA = """
local previous = redis.call('GET', KEYS[1])
if previous then
    return previous
end
local message_id = redis.call(
    'XADD', KEYS[2], 'MAXLEN', '~', '10000', '*',
    'run_id', ARGV[1], 'payload', ARGV[2],
    'enqueued_at', ARGV[3], 'due_ts', ARGV[4]
)
redis.call('SET', KEYS[1], message_id)
return message_id
"""

    async def enqueue_job(
        self,
        run_id: str,
        payload: dict[str, Any],
        delay_ms: int = 0,
        deduplicate_by_run_id: bool = False,
    ) -> str:
        """Enqueue a job now, after a delay, or idempotently per run.

        Delayed jobs are parked in a sorted set by due timestamp; jobs with
        ``deduplicate_by_run_id`` use an atomic Lua script so a run is only
        enqueued once while its dedupe key exists.

        Args:
            run_id: Id of the run the job belongs to.
            payload: JSON-serializable job payload.
            delay_ms: Non-negative delay in milliseconds; > 0 defers the job.
            deduplicate_by_run_id: When True, dedupe on the run id.

        Returns:
            The Redis stream message id, or a ``delayed:<due_ts>`` marker.
        """
        client = await self.get_client()
        due_ts = (time.time() * 1000) + delay_ms
        job_msg = {
            "run_id": run_id,
            "payload": json.dumps(payload),
            "enqueued_at": str(time.time()),
            "due_ts": str(due_ts),
        }
        if delay_ms > 0:
            delay_key = f"{self.stream_key}:delayed"
            await client.zadd(delay_key, {json.dumps(job_msg): due_ts})
            return f"delayed:{due_ts}"

        if deduplicate_by_run_id:
            return await client.eval(
                self.IDEMPOTENT_ENQUEUE_LUA,
                2,
                f"{self.stream_key}:run:{run_id}",
                self.stream_key,
                run_id,
                job_msg["payload"],
                job_msg["enqueued_at"],
                job_msg["due_ts"],
            )
        msg_id = await client.xadd(
            name=self.stream_key, fields=job_msg, maxlen=10000, approximate=True
        )
        return msg_id

    ATOMIC_RESCHEDULE_LUA = """
local dedupe_key = KEYS[1]
local stream_key = KEYS[2]
local delay_key = KEYS[3]
local group_name = ARGV[1]
local msg_id = ARGV[2]
local run_id = ARGV[3]
local payload = ARGV[4]
local enqueued_at = ARGV[5]
local due_ts = tonumber(ARGV[6])
local now_ms = tonumber(ARGV[7])

local previous = redis.call('GET', dedupe_key)
if not previous then
    if due_ts > now_ms then
        local member = cjson.encode({
            run_id = run_id,
            payload = payload,
            enqueued_at = enqueued_at,
            due_ts = tostring(due_ts)
        })
        redis.call('ZADD', delay_key, due_ts, member)
        previous = 'delayed:' .. tostring(due_ts)
    else
        previous = redis.call(
            'XADD', stream_key, 'MAXLEN', '~', '10000', '*',
            'run_id', run_id, 'payload', payload,
            'enqueued_at', enqueued_at, 'due_ts', tostring(due_ts)
        )
    end
    redis.call('SET', dedupe_key, previous)
end
redis.call('XACK', stream_key, group_name, msg_id)
return previous
"""

    async def reschedule_job(
        self,
        run_id: str,
        payload: dict[str, Any],
        msg_id: str,
        delay_ms: int = 0,
        dedupe_key: str | None = None,
    ) -> str:
        """Atomically acknowledge a failed attempt and re-enqueue its job.

        The job is delayed or immediately re-added under a dedupe key, and the
        original message is acknowledged in the same Lua script so a retry
        cannot be scheduled twice.

        Args:
            run_id: Id of the run the job belongs to.
            payload: JSON-serializable job payload.
            msg_id: Stream message id of the failed attempt to acknowledge.
            delay_ms: Non-negative delay before retrying.
            dedupe_key: Optional dedupe key; defaults to a retry key derived
                from the stream, run, and message ids.

        Returns:
            The stored dedupe value (message id or ``delayed:<due_ts>``) from
            the script.

        Raises:
            ValueError: If ``delay_ms`` is not a non-negative integer or
                ``msg_id`` is empty.
        """
        if isinstance(delay_ms, bool) or not isinstance(delay_ms, int) or delay_ms < 0:
            raise ValueError("delay_ms must be a non-negative integer.")
        if not msg_id:
            raise ValueError("msg_id is required to acknowledge the failed attempt.")

        client = await self.get_client()
        now_ms = time.time() * 1000
        due_ts = now_ms + delay_ms
        key = dedupe_key or f"{self.stream_key}:retry:{run_id}:{msg_id}"
        return await client.eval(
            self.ATOMIC_RESCHEDULE_LUA,
            3,
            key,
            self.stream_key,
            f"{self.stream_key}:delayed",
            self.group_name,
            msg_id,
            run_id,
            json.dumps(payload),
            str(time.time()),
            str(due_ts),
            str(now_ms),
        )

    PROMOTION_LUA = """
local delay_key = KEYS[1]
local stream_key = KEYS[2]
local max_score = ARGV[1]
local limit = tonumber(ARGV[2]) or 10

local items = redis.call('ZRANGEBYSCORE', delay_key, 0, max_score, 'LIMIT', 0, limit)
local promoted = 0
for i, item_str in ipairs(items) do
    local removed = redis.call('ZREM', delay_key, item_str)
    if removed > 0 then
        local data = cjson.decode(item_str)
        local xadd_args = {'XADD', stream_key, 'MAXLEN', '~', '10000', '*'}
        for k, v in pairs(data) do
            table.insert(xadd_args, k)
            table.insert(xadd_args, tostring(v))
        end
        redis.call(unpack(xadd_args))
        promoted = promoted + 1
    end
end
return promoted
"""

    async def claim_job(
        self,
        worker_id: str,
        block_ms: int = CLAIM_BLOCK_MS,
        min_idle_time: int = 30000,
    ) -> dict[str, Any] | None:
        """Claim the next available job for a worker.

        Promotes due delayed jobs first, tries to autoclaim a message that has
        been idle for ``min_idle_time``, and otherwise blocks for a new message.

        Args:
            worker_id: Consumer name recorded by the consumer group.
            block_ms: Milliseconds to block waiting for a new message.
            min_idle_time: Minimum idle milliseconds before autoclaiming.

        Returns:
            Job dict with ``msg_id``, ``run_id``, decoded ``payload``, and
            ``reclaimed`` flag, or None when nothing is available.

        Raises:
            ValueError: If ``min_idle_time`` is not a non-negative integer.
        """
        if isinstance(min_idle_time, bool) or not isinstance(min_idle_time, int):
            raise ValueError("min_idle_time must be an integer number of milliseconds.")
        if min_idle_time < 0:
            raise ValueError("min_idle_time must be greater than or equal to zero.")

        client = await self.get_client()

        delay_key = f"{self.stream_key}:delayed"
        now_ms = time.time() * 1000
        await client.eval(self.PROMOTION_LUA, 2, delay_key, self.stream_key, str(now_ms), 10)

        try:
            autoclaimed = await client.xautoclaim(
                name=self.stream_key,
                groupname=self.group_name,
                consumername=worker_id,
                min_idle_time=min_idle_time,
                start_id="0-0",
                count=1,
            )
            if autoclaimed and len(autoclaimed) >= 2 and autoclaimed[1]:
                msg = autoclaimed[1][0]
                msg_id = msg[0]
                data = msg[1]
                return {
                    "msg_id": msg_id,
                    "run_id": data["run_id"],
                    "payload": json.loads(data["payload"]),
                    "reclaimed": True,
                }
        except Exception as e:
            logger.debug(f"Autoclaim pass: {e}")

        resp = await client.xreadgroup(
            groupname=self.group_name,
            consumername=worker_id,
            streams={self.stream_key: ">"},
            count=1,
            block=block_ms,
        )
        if resp and resp[0] and resp[0][1]:
            msg = resp[0][1][0]
            msg_id = msg[0]
            data = msg[1]
            return {
                "msg_id": msg_id,
                "run_id": data["run_id"],
                "payload": json.loads(data["payload"]),
                "reclaimed": False,
            }
        return None

    async def ack_job(self, msg_id: str) -> None:
        """Acknowledge a processed message in the consumer group.

        Args:
            msg_id: Stream message id to acknowledge.
        """
        client = await self.get_client()
        await client.xack(self.stream_key, self.group_name, msg_id)

    LUA_REFRESH_LEASE = """
local key = KEYS[1]
local token = ARGV[1]
local pexpire_ms = tonumber(ARGV[2])

if redis.call('GET', key) == token then
    return redis.call('PEXPIRE', key, pexpire_ms)
else
    return 0
end
"""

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
            await self.client.aclose()
            self.client = None
