import os
import redis.asyncio as redis
from config.config import REDIS_PASSWORD, REDIS_URL

_redis_url = REDIS_URL

redis_client = (
    redis.from_url(
        _redis_url,
        password=REDIS_PASSWORD or None,
        decode_responses=True,
        max_connections=100,
        socket_connect_timeout=5,
        socket_timeout=10,
        retry_on_timeout=True,
    )
    if _redis_url
    else None
)