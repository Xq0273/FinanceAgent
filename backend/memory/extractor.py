from backend.core.logger import get_logger

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from backend.core.factory import get_chat_model
from backend.core.settings import settings
from backend.memory.store import MemoryStore
from backend.memory.types import MemoryCandidate, MemoryItem

logger = get_logger(__name__)


class LLMExtraction(BaseModel):
    memories: list[dict] = Field(
        default_factory=list,
        description="提取的记忆列表，每项包含 content, importance(0~1)",
    )


EXTRACTION_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是一个记忆提取助手。分析用户查询和你的回复，提取值得记住的关键信息。\n\n"
        "只提取重要的、值得长期记住的信息。忽略客套话和临时性内容。\n"
        "importance 评分 0~1：0.5 为一般，0.8 为重要，0.3 为轻微。",
    ),
    (
        "user",
        "用户查询：{query}\n系统回复：{response}",
    ),
])


class MemoryExtractor:
    def __init__(self, store: MemoryStore):
        self._store = store
        self._llm = None

    def _get_llm(self):
        if self._llm is None:
            self._llm = get_chat_model(settings.memory_extraction_model, settings.memory_extraction_base_url, settings.memory_extraction_api_key, temperature=0.0)
        return self._llm

    async def extract(
        self, user_id: str, query: str, response: str
    ) -> list[MemoryCandidate]:
        if not response or len(query) < 5:
            return []

        structured_llm = self._get_llm().with_structured_output(LLMExtraction)
        try:
            result: LLMExtraction = await structured_llm.ainvoke(
                EXTRACTION_PROMPT.format_messages(query=query, response=response)
            )
        except Exception as e:
            logger.warning(f"记忆提取LLM失败: {e}")
            return []

        candidates = []
        for raw in result.memories:
            try:
                candidates.append(MemoryCandidate(
                    content=raw.get("content", ""),
                    importance=min(1.0, max(0.0, float(raw.get("importance", 0.5)))),
                ))
            except Exception as e:
                logger.warning(f"跳过无效记忆候选: {e}")
        return candidates

    async def consolidate(self, user_id: str, candidates: list[MemoryCandidate]):
        for cand in candidates:
            # 遍历所有记忆候选，逐一插入存储
            await self._insert_new(user_id, cand)
        # 获取该用户当前存储的记忆总数
        count = await self._store.count_by_user(user_id)
        # 检查是否超过每个用户的最大记忆数量限制
        if count > settings.memory_max_per_user:
            # 执行淘汰策略，移除低优先级记忆
            await self._cull(user_id)

    async def _insert_new(self, user_id: str, candidate: MemoryCandidate):
        from backend.rag.models.embedding_model import get_embedding_model
        embedder = get_embedding_model()
        embedding = await embedder.aget_text_embedding(candidate.content)
        item = MemoryItem(
            user_id=user_id,
            content=candidate.content,
            importance=candidate.importance,
            embedding=embedding,
        )
        await self._store.insert(item)

    async def _cull(self, user_id: str):
        # 获取重要性最低的前50条记忆（候选淘汰列表）
        to_remove = await self._store.get_least_important(user_id, limit=50)
        # 过滤出重要性评分低于阈值的记忆ID
        ids = [m.id for m in to_remove if m.importance < settings.memory_importance_threshold]
        if ids:
            # 批量删除这些记忆项
            await self._store.delete_batch(user_id, ids)
            logger.info(f"记忆裁剪: 移除 {len(ids)} 条 (用户 {user_id})")
