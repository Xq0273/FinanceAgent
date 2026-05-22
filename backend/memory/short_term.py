import json
from backend.core.logger import get_logger
from datetime import datetime
from typing import Optional

import redis.asyncio as redis
from langchain_core.prompts import ChatPromptTemplate

from backend.core.factory import get_redis, get_chat_model
from backend.core.settings import settings

logger = get_logger(__name__)


class ShortTermMemoryManager:
    def __init__(self):
        self._redis_client: Optional[redis.Redis] = None

    async def initialize(self):
        if not self._redis_client:
            self._redis_client = await get_redis()
            try:
                await self._redis_client.ping()
                logger.info(f"短期记忆Redis连接成功 | TTL: {settings.session_ttl}s")
            except Exception as e:
                self._redis_client = None
                logger.error(f"Redis连接失败: {str(e)}")
                raise

    def _get_history_key(self, session_id: str, user_id: Optional[str]) -> str:
        return f"user:{user_id}:session:{session_id}:messages"

    def _get_summary_key(self, session_id: str, user_id: Optional[str]) -> str:
        return f"user:{user_id}:session:{session_id}:summary"

    async def add_message(self, session_id: str, role: str, content: str, user_id):
        if self._redis_client is None:
            await self.initialize()
        key = self._get_history_key(session_id, user_id)
        message = {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        }

        async with self._redis_client.pipeline(transaction=True) as pipe:
            await (
                pipe.rpush(key, json.dumps(message, ensure_ascii=False))
                .expire(key, settings.session_ttl)
                .execute()
            )

        message_count = await self._redis_client.llen(key)
        logger.info(f"消息已添加 | 会话ID: {session_id} | 角色: {role} | 消息数: {message_count}")

        if message_count > settings.summary_threshold * 2:
            await self._trigger_summary(session_id,user_id)

    async def _trigger_summary(self, session_id: str, user_id: str):
        logger.info(f"达到阈值，触发会话摘要压缩 | 会话ID: {session_id}")

        history_key = self._get_history_key(session_id, user_id)
        summary_key = self._get_summary_key(session_id, user_id)

        all_messages = await self._redis_client.lrange(history_key, 0, -1)
        keep_count = settings.max_recent_turns * 2

        if len(all_messages) <= keep_count:
            return

        split_index = len(all_messages) - keep_count
        while 0 < split_index < len(all_messages):
            msg_dict = json.loads(all_messages[split_index])
            if msg_dict.get("role") == "user":
                break
            split_index -= 1

        old_messages = all_messages[:split_index]
        actual_keep_count = len(all_messages) - split_index

        existing_summary_bytes = await self._redis_client.get(summary_key)
        existing_summary = existing_summary_bytes.decode('utf-8') if existing_summary_bytes else "无历史摘要"

        old_messages_text = "\n".join([
            f"{json.loads(m).get('role', 'user')}: {json.loads(m).get('content', '')}"
            for m in old_messages
        ])

        llm = get_chat_model(settings.summary_model, temperature=0.1)

        prompt = ChatPromptTemplate.from_template("""
            你是一个记忆压缩助手。请根据【旧的历史摘要】和【新增的早期对话】，将它们融合成一份全新的、高度浓缩的摘要。
            保留用户的核心查询目标、关键数据结论、偏好意图。丢弃客套话。

            【旧的历史摘要】：
            {existing_summary}

            【新增的早期对话】：
            {history}

            请直接输出合并后的最新摘要：
        """)

        try:
            summary_result = await llm.ainvoke(prompt.format(
                existing_summary=existing_summary,
                history=old_messages_text
            ))

            new_summary = summary_result.content

            async with self._redis_client.pipeline(transaction=True) as pipe:
                await (
                    pipe.setex(summary_key, settings.session_ttl, new_summary)
                    .ltrim(history_key, -actual_keep_count, -1)
                    .expire(history_key, settings.session_ttl)
                    .execute()
                )

            logger.info(f"记忆压缩完成 | 滚动保留最近 {actual_keep_count // 2} 轮 | 新摘要长度: {len(new_summary)}")
        except Exception as e:
            logger.error(f"记忆压缩失败: {str(e)}", exc_info=True)

    async def get_compressed_context(self, session_id: str, user_id: Optional[str]) -> str:
        """获取压缩后的上下文（摘要 + 最近N轮）"""
        if self._redis_client is None:
            await self.initialize()
        summary_bytes = await self._redis_client.get(self._get_summary_key(session_id, user_id))
        summary = summary_bytes.decode('utf-8') if summary_bytes else ""

        history_key = self._get_history_key(session_id, user_id)
        recent_messages_raw = await self._redis_client.lrange(history_key, 0, -1)

        parts = []
        if summary:
            parts.append(f"【历史摘要】\n{summary}\n")

        if recent_messages_raw:
            recent_text = "\n".join([
                f"{json.loads(m)['role']}: {json.loads(m)['content']}"
                for m in recent_messages_raw
            ])
            parts.append(f"【最近对话】\n{recent_text}")

        return "\n\n".join(parts) if parts else "无历史对话"

    async def close(self):
        if self._redis_client:
            await self._redis_client.close()
