import logging
import os
from typing import Any

from .redis_lease_events import RedisLeaseAndEventsMixin
from .redis_stream_ops import RedisStreamOpsMixin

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




class RedisStreamJobQueue(RedisStreamOpsMixin, RedisLeaseAndEventsMixin):
    """Redis Streams job queue, lease manager, and event pub/sub."""
