import hashlib
import json
from backend.core.logger import get_logger
import time
from typing import Optional

import numpy as np

from backend.core.settings import settings
from backend.core.factory import get_redis
from backend.rag.models.embedding_model import get_embedding_model

logger = get_logger(__name__)

PREFIX = "cache:v3"
LRU_ZSET = f"{PREFIX}:lru"


class SemanticCacheService:
    """语义缓存服务。

    两层缓存：
    - 第一层：查询 MD5 精确匹配（O(1)）
    - 第二层：客户端余弦相似度匹配（遍历前缀扫描）

    不依赖 RediSearch，仅使用 Redis 原生 Hash + SortedSet。
    """

    def __init__(self):
        self.ttl = settings.l1_cache_ttl
        self._mode = settings.cache_mode
        self._threshold = 0.85
        self._embedder = None

    def _get_embedder(self):
        if self._embedder is None:
            self._embedder = get_embedding_model(
                provider=settings.embed_provider,
                model_name=settings.embed_model_name,
            )
        return self._embedder

    async def init_vector_index(self):
        logger.info(f"缓存模式: {self._mode} | 语义阈值: {self._threshold}")

    def _normalize(self, text: str) -> str:
        import re
        q = text.strip().lower()
        q = re.sub(r'[^\w\u4e00-\u9fa5]+', '', q)
        return q

    async def get_by_query(self, query: str) -> Optional[str]:
        if not query:
            return None
        if self._mode == "hash":
            return await self._get_exact(query)
        elif self._mode == "semantic":
            return await self._get_semantic(query)
        return None

    async def set(self, query: str, answer: str) -> None:
        if not query or not answer:
            return
        if self._mode == "hash":
            await self._set_exact(query, answer)
        elif self._mode == "semantic":
            await self._set_semantic(query, answer)

    async def _get_exact(self, query: str) -> Optional[str]:
        key = self._exact_key(query)
        try:
            redis = await get_redis()
            data = await redis.get(key)
            if data:
                await redis.zincrby(LRU_ZSET, 1, key)
                return data.decode() if isinstance(data, bytes) else data
        except Exception as e:
            logger.warning(f"精确缓存读取失败: {e}")
        return None

    async def _set_exact(self, query: str, answer: str) -> None:
        key = self._exact_key(query)
        try:
            redis = await get_redis()
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.setex(key, self.ttl, answer)
                await pipe.zadd(LRU_ZSET, {key: time.time()})
                await pipe.execute()
        except Exception as e:
            logger.warning(f"精确缓存写入失败: {e}")

    def _exact_key(self, query: str) -> str:
        norm = self._normalize(query)
        h = hashlib.md5(norm.encode()).hexdigest()
        return f"{PREFIX}:exact:{h}"

    async def _get_semantic(self, query: str) -> Optional[str]:
        """
        通过语义相似性检索缓存，支持近似匹配而非精确匹配。

        将查询字符串转换为向量表示，遍历Redis中所有语义缓存项，
        通过余弦相似度计算找到最相似的缓存结果。适用于问答场景中
        用户提问表述不同但语义相近的情况。

        算法流程：
        1. 将查询转换为向量嵌入
        2. 遍历Redis中所有语义缓存键（SCAN增量迭代）
        3. 批量获取向量和答案数据
        4. 计算余弦相似度并记录最佳匹配
        5. 返回相似度超过阈值的最佳答案

        Args:
            query: 用户查询字符串

        Returns:
            Optional[str]: 找到匹配时返回答案字符串，未找到或异常时返回None
        """
        start = time.time()
        try:
            embedder = self._get_embedder()
            q_vec = np.array(await embedder.aget_query_embedding(query), dtype=np.float32)

            redis = await get_redis()
            # SCAN命令游标，初始化为b'0'表示从头开始
            cursor = b'0'
            best_score = self._threshold
            best_answer = None
            best_key = None

            while cursor:
                cursor, keys = await redis.scan(cursor, match=f"{PREFIX}:sem:*", count=200)
                if not keys:
                    continue
                pipe = redis.pipeline(transaction=False)
                for k in keys:
                    await pipe.hget(k, b"v")
                    await pipe.hget(k, b"a")
                results = await pipe.execute()

                for i in range(0, len(results), 2):
                    vec_bytes = results[i]
                    answer = results[i + 1]
                    if not vec_bytes or not answer:
                        continue
                    stored_vec = np.frombuffer(vec_bytes, dtype=np.float32)
                    dot = np.dot(q_vec, stored_vec)
                    norm = np.linalg.norm(q_vec) * np.linalg.norm(stored_vec)
                    sim = float(dot / norm) if norm > 0 else 0.0
                    if sim > best_score:
                        best_score = sim
                        best_answer = answer.decode() if isinstance(answer, bytes) else answer
                        best_key = keys[i // 2]

            if best_answer:
                elapsed = round((time.time() - start) * 1000, 2)
                logger.info(f"语义缓存命中 | 相似度: {best_score:.4f} | 耗时: {elapsed}ms")
                if best_key:
                    await redis.zincrby(LRU_ZSET, 1, best_key)
                return best_answer

            logger.info(f"语义缓存未命中 | 最高相似度低于 {self._threshold}")
        except Exception as e:
            logger.warning(f"语义缓存检索失败: {e}")
        return None

    async def _set_semantic(self, query: str, answer: str) -> None:
        try:
            embedder = self._get_embedder()
            vec = await embedder.aembed_query(query)
            vec_bytes = np.array(vec, dtype=np.float32).tobytes()

            h = hashlib.md5(self._normalize(query).encode()).hexdigest()
            key = f"{PREFIX}:sem:{h}"

            redis = await get_redis()
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.hset(key, mapping={"v": vec_bytes, "a": answer, "q": query})
                await pipe.expire(key, self.ttl)
                await pipe.zadd(LRU_ZSET, {key: time.time()})
                await pipe.execute()
        except Exception as e:
            logger.warning(f"语义缓存写入失败: {e}")

    async def invalidate_all(self) -> None:
        try:
            redis = await get_redis()
            cursor = b'0'
            count = 0
            while cursor:
                cursor, keys = await redis.scan(cursor, match=f"{PREFIX}:*", count=100)
                if keys:
                    await redis.unlink(*keys)
                    count += len(keys)
            logger.info(f"缓存清理: {count} 条")
        except Exception as e:
            logger.error(f"缓存清理异常: {e}")
