import asyncio
from backend.core.logger import get_logger
import time

from backend.core.factory import get_redis

logger = get_logger(__name__)

KEY_PREFIX = "ratelimit:v1"
REFILL_RATE = 10
CAPACITY = 20
WINDOW_MS = 1000


class TokenBucket:
    """Redis 令牌桶限流器。每个 tenant 独立桶。"""

    def __init__(self, rate: float = REFILL_RATE, capacity: int = CAPACITY):
        self.rate = rate
        self.capacity = capacity
        self._key_prefix = f"{KEY_PREFIX}:bucket"

    async def acquire(self, tenant_id: str = "default", tokens: int = 1) -> bool:
        """
        尝试从令牌桶获取指定数量的令牌，实现分布式限流。

        采用令牌桶算法，支持多租户隔离，使用Redis作为分布式存储后端。
        当Redis不可用时采用fail-open策略，放行请求以保证服务可用性。

        Args:
            tenant_id: 租户ID，用于隔离不同租户的限流策略，默认为"default"
            tokens: 请求的令牌数量，默认为1

        Returns:
            bool: True表示获取令牌成功（允许请求），False表示限流（拒绝请求）
        """
        key = f"{self._key_prefix}:{tenant_id}"
        redis_client = await get_redis()
        now = time.time()

        try:
            async with redis_client.pipeline(transaction=True) as pipe:
                await pipe.hgetall(key)
                await pipe.time()
                results = await pipe.execute()

            data = results[0]
            redis_time = float(f"{results[1][0]}.{results[1][1]}") if results[1] else now

            last_refill = float(data.get(b"last_refill", 0)) if data else 0
            tokens_left = float(data.get(b"tokens", self.capacity)) if data else self.capacity

            elapsed = max(0, redis_time - last_refill)
            tokens_left = min(self.capacity, tokens_left + elapsed * self.rate)

            if tokens_left < tokens:
                return False

            tokens_left -= tokens
            async with redis_client.pipeline(transaction=True) as pipe:
                await pipe.hset(key, mapping={"tokens": tokens_left, "last_refill": redis_time})
                await pipe.expire(key, 3600)
                await pipe.execute()
            return True

        except Exception as e:
            logger.warning(f"令牌桶检查失败，放行: {e}")
            return True
