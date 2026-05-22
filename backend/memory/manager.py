from backend.core.logger import get_logger
from typing import Optional

from backend.core.settings import settings
from backend.memory.extractor import MemoryExtractor
from backend.memory.store import MemoryStore

logger = get_logger(__name__)


class MemoryManager:
    def __init__(self):
        self._store: Optional[MemoryStore] = None
        self._extractor: Optional[MemoryExtractor] = None

    async def initialize(self):
        self._store = MemoryStore()
        await self._store.initialize()
        self._extractor = MemoryExtractor(self._store)
        logger.info("MemoryManager 初始化完成")

    async def close(self):
        if self._store:
            await self._store.close()
        logger.info("MemoryManager 已关闭")

    @property
    def store(self) -> MemoryStore:
        assert self._store is not None, "MemoryManager not initialized"
        return self._store

    async def load_context(self, user_id: str, query: str) -> str:
        # 基于语义相似度检索与当前查询相关的记忆项列表
        memories = await self.retrieve(user_id, query)
        if not memories:
            return ""
        parts = [m.to_context() for m in memories]
        return "\n".join(parts)

    async def retrieve(self, user_id: str, query: str) -> list:
        from backend.rag.models.embedding_model import get_embedding_model
        embedder = get_embedding_model()
        embedding = await embedder.aget_query_embedding(query)
        scored = await self._store.search_hybrid(user_id, embedding, top_k=settings.memory_top_k)
        return [item for item, _ in scored]

    async def save(self, user_id: str, query: str, response: str):
        try:
            candidates = await self._extractor.extract(user_id, query, response)
            if candidates:
                await self._extractor.consolidate(user_id, candidates)
        except Exception as e:
            logger.warning(f"记忆保存失败: {e}", exc_info=True)
