import asyncio
from backend.core.logger import get_logger
from typing import Optional
import redis.asyncio as redis

from backend.core.settings import settings

logger = get_logger(__name__)


class RedisClient:
    """Redis连接单例管理"""

    _instance: Optional[redis.Redis] = None
    _lock: Optional[asyncio.Lock] = None

    @classmethod
    async def get_instance(cls) -> redis.Redis:
        # 惰性初始化异步锁，确保它绑定在 FastAPI 当前真正运行的 Event Loop 上
        if cls._lock is None:
            cls._lock = asyncio.Lock()

        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    cls._instance = redis.from_url(
                        settings.redis_url,
                        encoding="utf-8",
                        decode_responses=False,
                        max_connections=50,
                        socket_timeout=5.0,
                        socket_connect_timeout=3.0
                    )
                    await cls._instance.ping()
                    logger.info(
                        f"Redis连接已建立 | 最大连接数: 50 | 超时时间: 5.0s"
                    )

        return cls._instance

    @classmethod
    async def close(cls):
        if cls._instance:
            await cls._instance.aclose()
            cls._instance = None
            logger.info("Redis连接已关闭")


# 全局函数
async def get_redis() -> redis.Redis:
    return await RedisClient.get_instance()