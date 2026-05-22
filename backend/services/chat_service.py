import asyncio
import json
from backend.core.logger import get_logger
import time
from typing import AsyncGenerator, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph.state import CompiledStateGraph

from backend.core.harness import WorkflowContext
from backend.core.rate_limiter import TokenBucket
from backend.memory.manager import MemoryManager
from backend.memory.short_term import ShortTermMemoryManager
from backend.services import SemanticCacheService
from backend.graph.nodes.orchestrator import has_financial_terms
from backend.graph.nodes.answer_agent import DEGRADED_PROMPT, _gather_materials
from backend.graph.state import AgentState
from backend.core.exceptions import ToolException, ModelLayerException
from backend.core.llm_safety import safe_llm_call
from backend.core.settings import settings

logger = get_logger(__name__)

NODE_LABELS = {
    "orchestrator": "正在分析您的需求...",
    "dispatcher": "正在调度任务...",
    "researcher": "正在检索财报数据...",
    "analyst": "正在分析财务指标...",
    "writer": "正在生成研报...",
    "human_review": "等待审批...",
    "answer_agent": "正在整理最终回复...",
}


class ChatService:
    def __init__(self, workflow: CompiledStateGraph, memory: MemoryManager):
        self.workflow = workflow
        self.memory = memory
        self.stm = ShortTermMemoryManager()
        self.cache = SemanticCacheService()
        self._bg_tasks: set[asyncio.Task] = set()

    async def initialize(self):
        await self.cache.init_vector_index()
        await self.stm.initialize()
        self._bucket = TokenBucket(rate=10, capacity=20)

    async def _invoke(self, query: str, ctx: WorkflowContext) -> AsyncGenerator[dict, None]:
        memory_context = ""
        if ctx.user_id:
            ltm = await self.memory.load_context(ctx.user_id, query)
            stm = await self.stm.get_compressed_context(ctx.session_id, ctx.user_id)
            memory_context = "\n\n".join(filter(None, [stm, ltm]))

        config = {
            "configurable": {"thread_id": ctx.session_id},
            "tags": [ctx.trace_id],
        }

        initial_state: AgentState = {
            "user_query": query,
            "memory_context": memory_context,
            "messages": [HumanMessage(content=query)],
            "next_action": "dispatch",
            "plan": [],
            "current_task": {},
            "current_tasks": [],
            "step_count": 0,
            "no_progress_count": 0,
            "replan_count": 0,
            "awaiting_user_response": False,
            "review_status": "",
            "review_comment": "",
            "draft_metadata": {},
            "writer_attempt": 0,
            "research_data": {},
            "analysis_data": {},
            "report_draft": "",
            "final_output": "",
            "needs_human_review": False,
            "_prev_done_count": 0,
        }

        current_node: str = ""
        async for event in self.workflow.astream_events(
            initial_state, config=config, version="v2"
        ):
            kind = event["event"]
            name = event.get("name", "")

            if kind == "on_chain_start" and name in NODE_LABELS:
                current_node = name
                yield {"type": "node_start", "node": name, "agent_status": NODE_LABELS[name]}

            elif kind == "on_chain_end" and name == current_node:
                current_node = ""

            elif kind == "on_chat_model_stream" and current_node == "answer_agent":
                chunk = event["data"]["chunk"]
                if chunk.content:
                    yield {"type": "token", "content": chunk.content}

            elif kind == "on_tool_end":
                output = event["data"].get("output", "")
                name = event.get("name", "")
                preview = {
                    "tool_name": name,
                    "status": "success" if output else "error",
                    "output": str(output)[:120],
                }
                yield {"type": "tool_result", "preview": preview}

    async def _resume_after_interrupt(
        self, ctx: WorkflowContext, state_update: Optional[dict] = None
    ) -> AsyncGenerator[dict, None]:
        config = {
            "configurable": {"thread_id": ctx.session_id},
            "tags": [ctx.trace_id],
        }
        # 如果存在状态更新（如审核结果），在恢复前先更新工作流状态
        if state_update:
            await self.workflow.aupdate_state(config, state_update, as_node="human_review")
        async for event in self.workflow.astream_events(
            None, config=config, version="v2"
        ):
            kind = event["event"]
            if kind == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                if chunk.content:
                    yield {"type": "token", "content": chunk.content}

    async def _get_state(self, session_id: str) -> Optional[dict]:
        config = {"configurable": {"thread_id": session_id}}
        for attempt in range(3):
            try:
                snapshot = await self.workflow.aget_state(config)
                if snapshot and snapshot.values:
                    values = dict(snapshot.values)
                    next_nodes = getattr(snapshot, 'next', ()) or ()
                    is_interrupted = len(next_nodes) > 0
                    values['_is_interrupted'] = is_interrupted
                    values['_next_nodes'] = list(next_nodes)
                    logger.info(f"[GetState] 成功 | thread={session_id} | interrupted={is_interrupted} | next={next_nodes}")
                    return values
                if attempt < 2:
                    logger.warning(f"[GetState] 快照为空，重试 {attempt+1}/3 | thread={session_id}")
                    await asyncio.sleep(0.3)
            except Exception as e:
                logger.error(f"[GetState] 异常 attempt={attempt+1}/3 | thread={session_id} | {type(e).__name__}: {e}")
                if attempt < 2:
                    await asyncio.sleep(0.3)
        logger.error(f"[GetState] 最终失败 | thread={session_id}")
        return None

    async def stream_chat(
        self, query: str, session_id: str = "default", user_id: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        start = time.time()

        tenant = user_id or session_id
        if not await self._bucket.acquire(tenant):
            yield f"data: {json.dumps({'error': '请求过于频繁，请稍后再试。'})}\n\n"
            return

        if len(query) < 10 and not has_financial_terms(query):
            reply = "您好！有什么金融问题我可以帮您？"
            yield f"data: {json.dumps({'content': reply})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
            return

        cached = await self.cache.get_by_query(query)
        if cached:
            for i in range(0, len(cached), 10):
                yield f"data: {json.dumps({'content': cached[i:i + 10], 'cached': True})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
            return

        ctx = WorkflowContext(session_id=session_id, user_id=user_id or "")

        try:
            answer_tokens_streamed = False
            async for event in self._invoke(query, ctx):
                if event["type"] == "node_start":
                    yield f"data: {json.dumps({'agent_status': event.get('agent_status', '')})}\n\n"
                elif event["type"] == "token":
                    answer_tokens_streamed = True
                    yield f"data: {json.dumps({'content': event['content']})}\n\n"
                elif event["type"] == "tool_result":
                    preview = event.get("preview", {})
                    yield f"data: {json.dumps({'tool_preview': preview}, ensure_ascii=False)}\n\n"

            # 在流式响应结束后获取最终状态
            state = await self._get_state(session_id)

            if state is None:
                logger.warning(f"[StreamChat] 状态获取失败，降级 | 会话:{session_id}")
                if answer_tokens_streamed:
                    yield f"data: {json.dumps({'done': True})}\n\n"
                    return
                degraded = "抱歉，系统处理您的请求时遇到内部异常。请稍后重试或简化您的问题。"
                for i in range(0, len(degraded), 15):
                    yield f"data: {json.dumps({'content': degraded[i:i + 15]})}\n\n"
                    await asyncio.sleep(0.005)
                yield f"data: {json.dumps({'done': True})}\n\n"
                return

            is_interrupted = state.get('_is_interrupted', False)
            needs_review = state.get("needs_human_review", False)

            if is_interrupted and needs_review:
                draft = state.get("report_draft", "")
                logger.info(f"[StreamChat] 触发审批 | 会话:{session_id} | 草稿长度:{len(draft)}")
                yield f"data: {json.dumps({'status': 'requires_approval', 'draft_content': draft, 'session_id': session_id})}\n\n"
                return

            if answer_tokens_streamed:
                answer = state.get("final_output", "") or state.get("report_draft", "")
                if answer:
                    if len(query) >= 10 or has_financial_terms(query):
                        self._bg_task(self.cache.set(query, answer))
                    self._bg_task(self.memory.save(user_id or "", query, answer))
                    self._bg_task(self.stm.add_message(session_id, "user", query, user_id))
                    self._bg_task(self.stm.add_message(session_id, "assistant", answer, user_id))
                yield f"data: {json.dumps({'done': True})}\n\n"
                return

            answer = state.get("final_output", "") or state.get("report_draft", "")
            if answer:
                for i in range(0, len(answer), 15):
                    yield f"data: {json.dumps({'content': answer[i:i + 15]})}\n\n"
                    await asyncio.sleep(0.005)
                # 条件性缓存机制：仅对有价值的查询进行缓存
                if len(query) >= 10 or has_financial_terms(query):
                    self._bg_task(self.cache.set(query, answer))
                # 后台异步执行后续任务（不阻塞响应流）
                # 保存长短期记忆
                self._bg_task(self.memory.save(user_id or "", query, answer))
                self._bg_task(self.stm.add_message(session_id, "user", query, user_id))
                self._bg_task(self.stm.add_message(session_id, "assistant", answer, user_id))

            yield f"data: {json.dumps({'done': True})}\n\n"

            # 计算并记录本次会话耗时
            elapsed = round((time.time() - start) * 1000, 2)
            logger.info(f"流式完成 | 会话:{session_id} | 耗时:{elapsed}ms")

        except GraphRecursionError as e:
            logger.warning(f"[StreamChat] 递归深度超限，降级回答 | 会话:{session_id} | {e}")
            state = await self._get_state(session_id)
            if state and (state.get("research_data") or state.get("analysis_data")):
                materials = _gather_materials(state)
                query = state.get("user_query", query)
                preferences = state.get("memory_context", "")
                try:
                    resp = await safe_llm_call(
                        messages=[
                            SystemMessage(content=DEGRADED_PROMPT.format(materials=materials, preferences=preferences or "无")),
                            HumanMessage(content=query),
                        ],
                        model_name=settings.answer_model_name,
                        base_url=settings.answer_base_url,
                        api_key=settings.answer_api_key,
                        model_kwargs={"temperature": 0.3},
                        max_retries=1,
                    )
                    text = resp.content.strip()
                    for i in range(0, len(text), 15):
                        yield f"data: {json.dumps({'content': text[i:i + 15]})}\n\n"
                        await asyncio.sleep(0.005)
                except Exception:
                    fallback = "抱歉，系统在处理您的请求时遇到了深度限制。以下为已有数据概要。\n\n" + materials[:500]
                    for i in range(0, len(fallback), 15):
                        yield f"data: {json.dumps({'content': fallback[i:i + 15]})}\n\n"
                        await asyncio.sleep(0.005)
            else:
                fallback = "抱歉，系统在处理您的请求时遇到了深度限制，且无可用数据。请简化问题后重试。"
                for i in range(0, len(fallback), 15):
                    yield f"data: {json.dumps({'content': fallback[i:i + 15]})}\n\n"
                    await asyncio.sleep(0.005)
            yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as e:
            err_type = type(e).__name__
            if isinstance(e, ToolException):
                logger.error(f"流式异常 [{err_type}] 工具 {e.tool_name}: {e.detail}")
            elif isinstance(e, ModelLayerException):
                logger.error(f"流式异常 [{err_type}] 模型: {e.detail}")
            else:
                logger.error(f"流式异常 [{err_type}]: {e}", exc_info=True)
            yield f"data: {json.dumps({'error': f'{err_type}: {str(e)[:100]}'})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"

    async def chat(
        self, query: str, session_id: str = "default", user_id: Optional[str] = None
    ) -> dict:
        start = time.time()

        if len(query) < 10 and not has_financial_terms(query):
            return {"status": "completed", "session_id": session_id, "answer": "您好！有什么金融问题我可以帮您？"}

        cached = await self.cache.get_by_query(query)
        if cached:
            return {"status": "completed", "session_id": session_id, "answer": cached, "cached": True}

        ctx = WorkflowContext(session_id=session_id, user_id=user_id or "")
        async for _ in self._invoke(query, ctx):
            pass

        state = await self._get_state(session_id)
        if not state:
            return {"status": "error", "message": "处理失败"}

        if state.get("needs_human_review"):
            return {
                "status": "requires_approval",
                "session_id": session_id,
                "draft_content": state.get("report_draft", ""),
                "message": "研报草稿已生成，请审批。",
            }

        answer = state.get("final_output", "") or state.get("report_draft", "")
        if answer:
            if len(query) >= 10 or has_financial_terms(query):
                self._bg_task(self.cache.set(query, answer))
            self._bg_task(self.memory.save(user_id or "", query, answer))
            self._bg_task(self.stm.add_message(session_id, "user", query, user_id))
            self._bg_task(self.stm.add_message(session_id, "assistant", answer, user_id))

        elapsed = round((time.time() - start) * 1000, 2)
        logger.info(f"同步完成 | 会话:{session_id} | 耗时:{elapsed}ms")
        return {"status": "completed", "session_id": session_id, "answer": answer}

    async def approve_workflow(
        self, session_id: str, is_approved: bool = True,
        user_id: Optional[str] = None, feedback: str = ""
    ) -> AsyncGenerator[str, None]:
        try:
            ctx = WorkflowContext(session_id=session_id, user_id=user_id or "")
            state = await self._get_state(session_id)
            if not state:
                yield f"data: {json.dumps({'error': '会话不存在'})}\n\n"
                return

            if not is_approved:
                feedback = feedback or "用户驳回，请修正报告中的数据或表达。"
                logger.info(f"[Approve] 驳回重写: {feedback[:80]}")
                yield f"data: {json.dumps({'agent_status': '驳回，正在根据反馈重写研报...'})}\n\n"
                async for event in self._resume_after_interrupt(
                    ctx, {"review_status": "rejected", "review_comment": feedback, "needs_human_review": True}
                ):
                    if event["type"] == "token":
                        yield f"data: {json.dumps({'content': event['content']})}\n\n"
                    elif event["type"] == "node_start" and event.get("node") == "writer":
                        yield f"data: {json.dumps({'agent_status': '正在重写研报...'})}\n\n"
                yield f"data: {json.dumps({'done': True})}\n\n"
                return

            yield f"data: {json.dumps({'agent_status': '审批通过，正在交付最终研报...'})}\n\n"

            draft = state.get("report_draft", "")
            async for event in self._resume_after_interrupt(
                ctx, {"review_status": "approved", "needs_human_review": False}
            ):
                if event["type"] == "token":
                    yield f"data: {json.dumps({'content': event['content']})}\n\n"

            final_state = await self._get_state(session_id)
            answer = final_state.get("final_output", "") or draft if final_state else draft

            if not answer:
                for i in range(0, len(draft), 15):
                    yield f"data: {json.dumps({'content': draft[i:i + 15]})}\n\n"
                    await asyncio.sleep(0.005)
                answer = draft

            original_query = state.get("user_query", "")
            if original_query:
                if len(original_query) >= 10 or has_financial_terms(original_query):
                    self._bg_task(self.cache.set(original_query, answer))
                self._bg_task(self.memory.save(user_id or "", original_query, answer))
                self._bg_task(self.stm.add_message(session_id, "user", original_query, user_id))
                self._bg_task(self.stm.add_message(session_id, "assistant", answer, user_id))

            yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as e:
            err_type = type(e).__name__
            if isinstance(e, ToolException):
                logger.error(f"[Approve] 工具异常 {e.tool_name}: {e.detail}")
            elif isinstance(e, ModelLayerException):
                logger.error(f"[Approve] 模型异常: {e.detail}")
            else:
                logger.error(f"[Approve] 异常: {err_type} {e}", exc_info=True)
            yield f"data: {json.dumps({'error': f'审批流程异常: {err_type}', 'done': True})}\n\n"

    def _bg_task(self, coro):
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        def _done(t: asyncio.Task):
            self._bg_tasks.discard(t)
            if t.cancelled():
                return
            exc = t.exception()
            if exc:
                logger.error(f"[ChatService] 后台任务异常: {type(exc).__name__}: {exc}")
        task.add_done_callback(_done)
