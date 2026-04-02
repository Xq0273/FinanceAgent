import asyncio
import json
import logging
import time
from typing import AsyncGenerator, Optional, Dict, Any

from langgraph.graph.state import CompiledStateGraph
from langchain_core.messages import HumanMessage

from backend.agent.memory import ShortTermMemoryManager, LongTermMemoryManager
from backend.rag.reranker.reranker import get_reranker
from backend.rag.retriever.retriever import get_retriever
from backend.services import SemanticCacheService

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(self, workflow_app: CompiledStateGraph):
        self.workflow_app = workflow_app
        self.short_mem = ShortTermMemoryManager()
        self.long_mem = LongTermMemoryManager()
        self.cache_service = SemanticCacheService()
        self._background_tasks = set()

    async def initialize(self):
        logger.info("[ChatService] 正在执行底层异步资源初始化...")
        await get_retriever()
        await get_reranker()
        await self.cache_service.init_vector_index()
        await self.short_mem.initialize()
        logger.info("[ChatService] 资源初始化完毕，服务就绪！")

    async def _load_memory_to_state(self, session_id: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """长短记忆加载"""
        short_term_summary = ""
        long_term_preferences = ""

        if session_id and user_id:
            await self.short_mem.initialize()
            short_term_summary = await self.short_mem.get_compressed_context(session_id, user_id) or ""

        if user_id:
            await self.long_mem.initialize()
            long_term_preferences = await self.long_mem.get_preference_for_context(user_id) or ""

        return {
            "short_term_summary": short_term_summary,
            "long_term_preferences": long_term_preferences
        }

    def _build_config(self, session_id: str) -> Dict[str, Any]:
        return {"configurable": {"thread_id": session_id}}

    async def chat(self, query: str, session_id: str = "default", user_id: Optional[str] = None) -> Dict[str, Any]:
        start_time = time.time()

        logger.info(f"开始处理聊天请求 | 会话ID: {session_id} | 用户ID: {user_id}")
        cached_result = await self.cache_service.get_by_query(query)
        if cached_result:
            logger.info(f"L1 缓存命中！直接返回 | 耗时: {round((time.time() - start_time) * 1000, 2)}ms")

            await self.short_mem.add_message(session_id, "user", query, user_id)
            await self.short_mem.add_message(session_id, "assistant", cached_result, user_id)
            return {
                "status": "completed",
                "session_id": session_id,
                "answer": cached_result,
                "cached": True
            }

        memory_data = await self._load_memory_to_state(session_id, user_id)
        config = self._build_config(session_id)

        initial_state = {
            "query": query,
            "user_id": user_id,
            "messages": [HumanMessage(content=query)],
            "short_term_summary": memory_data.get("short_term_summary", ""),
            "long_term_preferences": memory_data.get("long_term_preferences", "")
        }

        try:
            await self.short_mem.add_message(session_id, "user", query, user_id)
            final_state = await self.workflow_app.ainvoke(initial_state, config=config)
            state_snapshot = await self.workflow_app.aget_state(config)

            if state_snapshot.next and "human_approval" in state_snapshot.next:
                logger.warning(f"系统已挂起！等待用户审批研报。会话ID: {session_id}")
                draft = final_state.get("final_report", "草稿生成异常，未能获取。")
                return {
                    "status": "requires_approval",
                    "session_id": session_id,
                    "message": "深度研报草稿已生成，请审批。",
                    "draft_content": draft
                }

            final_report = final_state.get("final_report", "")
            if final_report:
                answer = final_report
            else:
                messages = final_state.get("messages", [])
                answer = messages[-1].content if messages else "系统未能生成有效回复。"

            if answer.strip():
                await self.short_mem.add_message(session_id, "assistant", answer, user_id)
                await self.cache_service.set(query, answer)
            if user_id:
                task = asyncio.create_task(self.long_mem.extract_and_update_preferences(user_id, query))
                self._background_tasks.add(task)
                task.add_done_callback(self._background_tasks.discard)

            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.info(f"聊天完成 | 会话ID: {session_id} | 耗时: {duration_ms}ms")

            return {
                "status": "completed",
                "session_id": session_id,
                "answer": answer
            }

        except Exception as e:
            logger.error(f"聊天失败 | 会话ID: {session_id} | 错误: {str(e)}", exc_info=True)
            return {"status": "error", "message": f"处理请求时发生错误: {str(e)}"}

    async def stream_chat(self, query: str, session_id: str = "default", user_id: Optional[str] = None) -> \
            AsyncGenerator[str, None]:
        """流式输出"""
        start_time = time.time()

        logger.info(f"开始流式处理聊天请求 | 会话ID: {session_id}")

        cached_result = await self.cache_service.get_by_query(query)
        if cached_result:
            logger.info("L1 缓存命中！触发极速流式返回")
            await self.short_mem.add_message(session_id, "user", query, user_id)
            await self.short_mem.add_message(session_id, "assistant", cached_result, user_id)

            chunk_size = 10
            for i in range(0, len(cached_result), chunk_size):
                yield f"data: {json.dumps({'content': cached_result[i:i + chunk_size], 'cached': True})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
            return
        memory_data = await self._load_memory_to_state(session_id, user_id)

        config = self._build_config(session_id)
        initial_state = {
            "query": query,
            "user_id": user_id,
            "messages": [HumanMessage(content=query)],
            "short_term_summary": memory_data.get("short_term_summary", ""),
            "long_term_preferences": memory_data.get("long_term_preferences", ""),

            "current_task": "",
            "research_count": 0,
            "next_node": "DirectResponseNode",
            "has_system_error": False,
            "needs_human_approval": True,
            "collected_data": "",
            "final_report": ""
        }

        try:
            await self.short_mem.add_message(session_id, "user", query, user_id)
            has_streamed_natively = False
            async for event in self.workflow_app.astream_events(initial_state, config=config, version="v2"):
                kind = event["event"]

                if kind == "on_chain_start":
                    node_name = event.get("name")
                    if node_name == "data_researcher":
                        yield f"data: {json.dumps({'agent_status': '数据研究员正在并发检索底层财务数据...'})}\n\n"
                    elif node_name == "writer_subgraph":
                        yield f"data: {json.dumps({'agent_status': '主笔与审计员正在沙盒中进行深度推演...'})}\n\n"

                    elif node_name == "direct_response":
                        yield f"data: {json.dumps({'agent_status': '解答部正在为您生成极速回复...'})}\n\n"
                if kind == "on_chat_model_stream":
                    event_tags = event.get("tags", [])
                    if "final_responder" in event_tags:
                        chunk = event["data"]["chunk"]
                        if chunk.content:
                            has_streamed_natively = True
                            yield f"data: {json.dumps({'content': chunk.content})}\n\n"

            state_snapshot = await self.workflow_app.aget_state(config)
            state_values = state_snapshot.values

            if state_snapshot.next and "human_approval" in state_snapshot.next:
                logger.warning(f"流式输出在断点处挂起！等待审批。")
                draft = state_snapshot.values.get("final_report", "草稿获取异常")

                yield f"data: {json.dumps({'status': 'requires_approval', 'message': '研报草稿已生成，请审批', 'draft_content': draft})}\n\n"
            else:
                final_report = state_values.get("final_report", "")
                final_answer = ""

                if final_report:
                    # 如果有研报，触发后台模拟流式推送
                    logger.info("提取到直接完结的静默研报，执行切片模拟推送...")
                    final_answer = final_report
                    chunk_size = 15
                    for i in range(0, len(final_answer), chunk_size):
                        yield f"data: {json.dumps({'content': final_answer[i:i + chunk_size]})}\n\n"
                        await asyncio.sleep(0.01)
                else:
                    # 如果没有研报，说明是普通对话兜底
                    final_messages = state_values.get("messages", [])
                    if final_messages:
                        final_answer = final_messages[-1].content
                        if not has_streamed_natively:
                            yield f"data: {json.dumps({'content': final_answer})}\n\n"

                # 后台落盘与长记忆更新
                if final_answer:
                    logger.info("语义缓存中...")
                    await self.short_mem.add_message(session_id, "assistant", final_answer, user_id)
                    await self.cache_service.set(query, final_answer)

                # 更新长记忆
                if user_id:
                    logger.info("更新长期记忆...")
                    task = asyncio.create_task(self.long_mem.extract_and_update_preferences(user_id, query))
                    self._background_tasks.add(task)
                    task.add_done_callback(self._background_tasks.discard)

                yield f"data: {json.dumps({'done': True})}\n\n"

            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.info(f"流式响应通道关闭 | 会话ID: {session_id} | 耗时: {duration_ms}ms")

        except Exception as e:
            logger.error(f"流式响应异常: {str(e)}", exc_info=True)
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    async def approve_workflow(self, session_id: str, is_approved: bool = True, user_id: Optional[str] = None) -> Dict[
        str, Any]:
        """
        前端用户点击“同意并生成”或“拒绝”时调用的接口。
        """
        logger.info(f"收到人工审批指令 | 会话ID: {session_id} | 结果: {is_approved}")
        config = self._build_config(session_id)

        try:
            state_snapshot = await self.workflow_app.aget_state(config)
            if not state_snapshot.next or "human_approval" not in state_snapshot.next:
                yield f"data: {json.dumps({'error': '该会话当前未处于待审批状态。'})}\n\n"
                return

            if not is_approved:
                logger.info(f"用户拒绝了研报，流程终止。")
                await self.workflow_app.aupdate_state(config, {"feedback": "已手动取消"}, as_node="human_approval")
                await self.workflow_app.ainvoke(None, config=config)
                yield f"data: {json.dumps({'content': '您已取消最终研报的生成。', 'done': True})}\n\n"
                return

            logger.info(f"用户已审批通过！")

            original_query = state_snapshot.values.get("query", "")
            draft = state_snapshot.values.get("final_report", "研报最终交付成功。")

            await self.workflow_app.aupdate_state(config, {"feedback": "approved"}, as_node="human_approval")

            await self.workflow_app.ainvoke(None, config=config)

            yield f"data: {json.dumps({'agent_status': '审批通过，正在交付最终研报...'})}\n\n"

            chunk_size = 15
            for i in range(0, len(draft), chunk_size):
                yield f"data: {json.dumps({'content': draft[i:i + chunk_size]})}\n\n"
                await asyncio.sleep(0.01)

            await self.short_mem.add_message(session_id, "assistant", draft, user_id)

            if original_query:
                logger.info("审批研报完成，正在写入语义缓存...")
                cache_task = asyncio.create_task(self.cache_service.set(original_query, draft))
                self._background_tasks.add(cache_task)
                cache_task.add_done_callback(self._background_tasks.discard)

                if user_id:
                    logger.info("审批研报完成，正在更新长期记忆...")
                    task = asyncio.create_task(self.long_mem.extract_and_update_preferences(user_id, original_query))
                    self._background_tasks.add(task)
                    task.add_done_callback(self._background_tasks.discard)

            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            logger.error(f"审批唤醒失败 | 会话ID: {session_id} | 错误: {str(e)}", exc_info=True)
            yield f"data: {json.dumps({'error': f'继续生成时发生错误: {str(e)}'})}\n\n"
