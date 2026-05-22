from backend.core.logger import get_logger
from datetime import datetime, timezone

import numpy as np

from backend.core.factory import get_redis
from backend.memory.types import MemoryItem

logger = get_logger(__name__)


class MemoryStore:
    def __init__(self):
        self._redis = None

    async def initialize(self):
        self._redis = await get_redis()
        logger.info("MemoryStore Redis 连接已建立")

    async def close(self):
        self._redis = None
        logger.info("MemoryStore 已关闭")

    def _memory_key(self, user_id: str, memory_id: str) -> str:
        return f"memory:{user_id}:{memory_id}"

    def _user_set_key(self, user_id: str) -> str:
        return f"memory:user:{user_id}:ids"

    async def insert(self, item: MemoryItem):
        # 生成记忆项的Redis键：格式为 memory:{user_id}:{id}
        key = self._memory_key(item.user_id, item.id)
        emb_bytes = np.array(item.embedding, dtype=np.float32).tobytes() if item.embedding else b""
        async with self._redis.pipeline(transaction=True) as pipe:
            # 将记忆项字段写入Hash结构
            await pipe.hset(key, mapping={
                "id": item.id,
                "user_id": item.user_id,
                "content": item.content,
                "importance": str(item.importance),
                "embedding": emb_bytes,
                "last_accessed": item.last_accessed.isoformat(),
            })
            # 将记忆项ID添加到用户的集合中
            await pipe.sadd(self._user_set_key(item.user_id), item.id)
            await pipe.execute()

    async def search_hybrid(
        self, user_id: str, embedding: list[float], top_k: int = 5
    ) -> list[tuple[MemoryItem, float]]:
        """
        混合搜索算法：基于语义相似度、重要性和时效性的综合评分检索

        该方法实现了记忆检索的核心算法，采用多维度评分融合策略：
        1. 语义相似度（40%权重）：通过余弦相似度计算查询与记忆的语义匹配度
        2. 重要性评分（30%权重）：记忆项本身的重要性评级
        3. 时效性评分（30%权重）：基于最后访问时间的衰减因子

        Args:
            user_id: 用户ID，标识要检索的用户记忆库
            embedding: 查询文本的向量嵌入（float列表）
            top_k: 返回的最大结果数量，默认5条

        Returns:
            带评分的记忆项列表，格式为 [(MemoryItem, score), ...]，按评分降序排列
        """
        # 获取用户的所有记忆ID集合
        ids = await self._redis.smembers(self._user_set_key(user_id))
        if not ids:
            return []
        # 批量获取所有记忆项详情
        pipe = self._redis.pipeline(transaction=False)
        for mid in ids:
            pipe.hgetall(self._memory_key(user_id, mid.decode() if isinstance(mid, bytes) else mid))
        results = await pipe.execute()

        q_vec = np.array(embedding, dtype=np.float32)
        now = datetime.now(timezone.utc)
        scored = []
        # 遍历所有记忆项，计算综合评分
        for raw in results:
            if not raw:
                continue
            emb_bytes = raw.get(b"embedding", b"")
            if not emb_bytes:
                continue
            stored_vec = np.frombuffer(emb_bytes, dtype=np.float32)
            # 计算余弦相似度
            dot = np.dot(q_vec, stored_vec)
            norm = float(np.linalg.norm(q_vec) * np.linalg.norm(stored_vec))
            sim = float(dot / norm) if norm > 0 else 0.0
            # 计算重要性和时效性评分
            item = self._hash_to_item(raw)
            # 1-相隔天数*缩放因子（0.05）
            days_since = (now - item.last_accessed.replace(tzinfo=timezone.utc)).days if item.last_accessed else 0
            recency = max(0.0, 1.0 - days_since * 0.05)
            # 综合评分：相似度 * 0.4 + 重要性 * 0.3 + 时效性 * 0.3
            score = sim * 0.4 + item.importance * 0.3 + recency * 0.3
            scored.append((item, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        top = scored[:top_k]

        now_str = now.isoformat()
        write_pipe = self._redis.pipeline(transaction=False)
        for item, _ in top:
            write_pipe.hset(self._memory_key(user_id, item.id), "last_accessed", now_str)
        await write_pipe.execute()

        return top

    async def count_by_user(self, user_id: str) -> int:
        return await self._redis.scard(self._user_set_key(user_id))

    async def get_least_important(self, user_id: str, limit: int = 50) -> list[MemoryItem]:
        """
        获取用户最不重要的记忆项列表，用于记忆淘汰策略

        该方法用于支持记忆裁剪功能，通过以下步骤实现：
        1. 获取用户所有记忆ID
        2. 批量查询记忆项详情
        3. 按重要性和访问时间排序
        4. 返回低优先级的记忆项供删除

        Args:
            user_id: 用户ID，标识要查询的用户
            limit: 返回的最大数量，默认50条

        Returns:
            按重要性升序排列的记忆项列表，重要性越低越靠前
        """
        # 获取用户的所有记忆ID集合
        ids = await self._redis.smembers(self._user_set_key(user_id))
        if not ids:
            return []

        pipe = self._redis.pipeline(transaction=False)
        for mid in ids:
            pipe.hgetall(self._memory_key(user_id, mid.decode() if isinstance(mid, bytes) else mid))
        results = await pipe.execute()

        items = []
        for raw in results:
            if not raw:
                continue
            items.append(self._hash_to_item(raw))

        # 排序策略：
        # 1. 首要按重要性(importance)升序排列（重要性低的在前）
        # 2. 其次按最后访问时间(last_accessed)升序排列（访问时间越早越靠前）
        items.sort(key=lambda x: (x.importance, x.last_accessed or datetime.min))
        return items[:limit]

    async def delete_batch(self, user_id: str, ids: list[str]):
        """
        批量删除用户的记忆项，确保数据一致性

        使用Redis事务性管道(transaction=True)保证原子性操作：
        1. 删除每个记忆项的Hash存储（memory:{user_id}:{memory_id}）
        2. 从用户记忆ID集合中移除对应ID（memory:user:{user_id}:ids）
        3. 获取删除后的剩余记忆数量

        Args:
            user_id: 用户ID，标识要删除记忆的用户
            ids: 要删除的记忆ID列表
        """
        if not ids:
            return
        async with self._redis.pipeline(transaction=True) as pipe:
            for mid in ids:
                await pipe.delete(self._memory_key(user_id, mid))
                await pipe.srem(self._user_set_key(user_id), mid)
            await pipe.scard(self._user_set_key(user_id))
            results = await pipe.execute()
        remaining = results[-1] if results else 0

    @staticmethod
    def _hash_to_item(raw: dict) -> MemoryItem:
        return MemoryItem(
            id=(raw.get(b"id") or b"").decode(),
            user_id=(raw.get(b"user_id") or b"").decode(),
            content=(raw.get(b"content") or b"").decode(),
            importance=float(raw.get(b"importance", 0.5)),
            last_accessed=datetime.fromisoformat((raw.get(b"last_accessed") or b"").decode()) if raw.get(b"last_accessed") else datetime.now(),
        )
