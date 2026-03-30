import hashlib
import logging
import time
import re
import numpy as np
from typing import Optional
from backend.core.settings import settings
from backend.core.factory import get_redis

from backend.rag.models.embedding_model import get_embedding_model

from redis.commands.search.query import Query
from redis.commands.search.field import TextField, VectorField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.exceptions import ResponseError

logger = logging.getLogger(__name__)


class SemanticCacheService:
    def __init__(self):
        self.mode = settings.cache_mode
        self.ttl = settings.l1_cache_ttl
        self.prefix = "l1_cache:v2"
        self.index_name = "idx:semantic_cache"
        self.similarity_threshold = 0.92

        if self.mode == "semantic":
            self.embedder = get_embedding_model(
                provider=settings.embed_provider,
                model_name=settings.embed_model_name,
            )

    async def init_vector_index(self):
        if self.mode != "semantic":
            return
        redis_client = await get_redis()
        try:
            await redis_client.ft(self.index_name).info()
            logger.info("Redis 向量索引已存在，无需创建。")

        except ResponseError:
            schema = (
                TextField("query_text"),
                TextField("answer"),
                VectorField("query_vector",
                            "FLAT",
                            {"TYPE": "FLOAT32", "DIM": settings.embed_dimension, "DISTANCE_METRIC": "COSINE"})
            )
            definition = IndexDefinition(prefix=[f"{self.prefix}:"], index_type=IndexType.HASH)
            await redis_client.ft(self.index_name).create_index(fields=schema, definition=definition)
            logger.info("成功在 Redis 中创建 Semantic Cache 向量索引！")

    def _normalize_query(self, query: str) -> str:
        """文本归一化"""
        q = query.strip().lower()
        q = re.sub(r'[^\w\u4e00-\u9fa5]+', '', q)
        return q

    async def get_by_query(self, query: str) -> Optional[str]:
        """按 Query 获取缓存结果"""
        if not query:
            return None

        if self.mode == "hash":
            return await self._get_exact(query)
        elif self.mode == "semantic":
            return await self._get_semantic(query)
        return None

    async def set(self, query: str, answer: str) -> None:
        """写入缓存"""
        if not query or not answer:
            return

        if self.mode == "exact":
            await self._set_exact(query, answer)
        elif self.mode == "semantic":
            await self._set_semantic(query, answer)

    async def _get_exact(self, query: str) -> Optional[str]:
        start_time = time.time()
        normalized_q = self._normalize_query(query)
        cache_key = f"{self.prefix}:exact:{hashlib.md5(normalized_q.encode('utf-8')).hexdigest()}"

        try:
            redis_client = await get_redis()
            cached = await redis_client.get(cache_key)
            if cached:
                duration_ms = round((time.time() - start_time) * 1000, 2)
                logger.info(f"[Exact] 极速降噪哈希命中 | 耗时: {duration_ms}ms")
                return cached.decode('utf-8') if isinstance(cached, bytes) else cached
        except Exception as e:
            logger.warning(f"L1哈希缓存读取失败: {str(e)}")
        return None

    async def _set_exact(self, query: str, answer: str) -> None:
        normalized_q = self._normalize_query(query)
        cache_key = f"{self.prefix}:exact:{hashlib.md5(normalized_q.encode('utf-8')).hexdigest()}"
        try:
            redis_client = await get_redis()
            await redis_client.setex(cache_key, self.ttl, answer)
        except Exception as e:
            logger.warning(f"L1哈希缓存写入失败: {str(e)}")

    async def _get_semantic(self, query: str) -> Optional[str]:
        start_time = time.time()
        try:

            query_vector = await self.embedder.aget_query_embedding(query)
            query_vector_bytes = np.array(query_vector, dtype=np.float32).tobytes()

            redis_client = await get_redis()

            q = Query("*=>[KNN 1 @query_vector $vec AS vector_score]") \
                .return_fields("answer", "vector_score") \
                .sort_by("vector_score") \
                .dialect(2)

            res = await redis_client.ft(self.index_name).search(
                q, query_params={"vec": query_vector_bytes}
            )

            if res.docs:
                # 余弦距离转为相似度 (Redis COSINE distance 范围是 0 到 2)
                # 相似度 = 1 - 距离
                distance = float(res.docs[0].vector_score)
                similarity = 1 - distance

                # 判断是否超过命中阈值
                if similarity >= self.similarity_threshold:
                    duration_ms = round((time.time() - start_time) * 1000, 2)
                    logger.info(f"[Semantic] 向量语义命中！相似度: {similarity:.4f} | 耗时: {duration_ms}ms")
                    return res.docs[0].answer
                else:
                    logger.info(
                        f"[Semantic] 未命中。最高相似度仅为 {similarity:.4f} (阈值 {self.similarity_threshold})")

        except Exception as e:
            logger.warning(f"语义缓存检索失败: {str(e)}")

        return None

    async def _set_semantic(self, query: str, answer: str) -> None:
        try:

            query_vector = await self.embedder.aembed_query(query)
            query_vector_bytes = np.array(query_vector, dtype=np.float32).tobytes()

            # 2. 存入 Redis Hash 结构中 (包含原文、向量、答案)
            cache_key = f"{self.prefix}:semantic:{hashlib.md5(query.encode('utf-8')).hexdigest()}"
            redis_client = await get_redis()

            mapping = {
                "query_text": query,
                "answer": answer,
                "query_vector": query_vector_bytes
            }

            async with redis_client.pipeline(transaction=True) as pipe:
                pipe = pipe.hset(cache_key, mapping=mapping)
                pipe = pipe.expire(cache_key, self.ttl)
                await pipe.execute()

            logger.info(f"[Semantic] 语义缓存已写入 | Query: {query[:15]}...")

        except Exception as e:
            logger.warning(f"语义缓存写入失败: {str(e)}")

    async def invalidate_all(self) -> None:
        try:
            redis_client = await get_redis()
            cursor = b'0'
            deleted_count = 0
            while cursor:
                cursor, keys = await redis_client.scan(cursor, match=f"{self.prefix}:*", count=100)
                if keys:
                    await redis_client.unlink(*keys)
                    deleted_count += len(keys)
            logger.info(f"L1缓存清理完毕 | 共清理 {deleted_count} 条。")
        except Exception as e:
            logger.error(f"缓存清除异常: {str(e)}", exc_info=True)


