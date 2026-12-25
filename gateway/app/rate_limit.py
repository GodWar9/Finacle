import redis.asyncio as redis
from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.metrics import RATE_LIMIT_EXCEEDED

settings = get_settings()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window rate limiter backed by Redis.

    Each authenticated merchant gets a counter that expires one second after
    its first increment. Requests above the configured limit are rejected.
    The first increment and expiry are separate Redis operations.
    """

    def __init__(self, app, redis_client: redis.Redis = None):
        super().__init__(app)
        self._redis = redis_client
        self.rate_limit = settings.rate_limit_per_sec

    @property
    def redis(self):
        if self._redis is not None:
            return self._redis
        import app.main as main_module

        return main_module.redis_client

    async def dispatch(self, request: Request, call_next):
        merchant_id = getattr(request.state, "merchant_id", None)
        if not merchant_id:
            return await call_next(request)

        if merchant_id == "anonymous":
            return await call_next(request)

        key = f"ratelimit:{merchant_id}"
        count = await self.redis.incr(key)

        if count == 1:
            await self.redis.expire(key, 1)

        if count > self.rate_limit:
            RATE_LIMIT_EXCEEDED.inc()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="rate limit exceeded",
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.rate_limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, self.rate_limit - count))
        return response
