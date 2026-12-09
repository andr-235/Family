from hashlib import sha256

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logger import logger
from app.core.utils.credentials import normalize_login


def _key(login: str) -> str:
    digest = sha256(normalize_login(login).encode()).hexdigest()
    return f"family:login-failures:{digest}"


class LoginLimiter:
    def __init__(self, client: Redis, max_failures: int, window_seconds: int) -> None:
        self._client = client
        self._max_failures = max_failures
        self._window_seconds = window_seconds

    async def retry_after(self, login: str) -> int | None:
        key = _key(login)
        try:
            async with self._client.pipeline() as pipe:
                pipe.get(key)
                pipe.pttl(key)
                count, ttl_ms = await pipe.execute()
        except RedisError:
            logger.warning("Redis unavailable | login rate limit skipped")
            return None

        if count is not None and int(count) >= self._max_failures and ttl_ms >= 0:
            return max(1, (ttl_ms + 999) // 1000)
        return None

    async def record_failure(self, login: str) -> None:
        key = _key(login)
        try:
            # NX keeps expiry anchored to the first failure.
            async with self._client.pipeline() as pipe:
                pipe.incr(key)
                pipe.expire(key, self._window_seconds, nx=True)
                await pipe.execute()
        except RedisError:
            logger.warning("Redis unavailable | login failure not recorded")

    async def reset(self, login: str) -> None:
        try:
            await self._client.delete(_key(login))
        except RedisError:
            logger.warning("Redis unavailable | login rate limit not reset")
