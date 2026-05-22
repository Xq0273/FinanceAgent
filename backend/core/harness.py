from backend.core.logger import get_logger
import time
from dataclasses import dataclass, field
from typing import Optional

import redis.asyncio as aioredis
from langgraph.checkpoint.redis.aio import AsyncRedisSaver
from langgraph.graph.state import CompiledStateGraph

from backend.core.factory import get_chat_model
from backend.core.lifecycle import BackgroundTaskManager, DegradationLevel
from backend.core.settings import settings
from backend.graph.workflow import build as build_workflow
from backend.memory.manager import MemoryManager
from backend.rag.models.embedding_model import get_embedding_model
from backend.rag.retriever.bm25_manager import BM25Manager

logger = get_logger(__name__)


@dataclass
class WorkflowContext:
    session_id: str
    user_id: str
    trace_id: str = ""


@dataclass
class AppResources:
    memory: MemoryManager = field(default_factory=MemoryManager)
    redis: Optional[aioredis.Redis] = None
    mcp_tools: list = field(default_factory=list)
    bg_tasks: BackgroundTaskManager = field(default_factory=BackgroundTaskManager)


class Harness:
    def __init__(self):
        self.resources: Optional[AppResources] = None
        self.workflow: Optional[CompiledStateGraph] = None
        # 服务降级级别
        self._degradation: int = DegradationLevel.NONE
        self._start_time: float = 0.0

    async def start(self) -> "Harness":
        self._start_time = time.time()
        logger.info("Harness 启动...")

        resources = AppResources()
        initialized = []
        try:
            logger.info("[1/8] 连接 Redis...")
            resources.redis = aioredis.from_url(
                settings.redis_url, encoding="utf-8", decode_responses=False,
                socket_timeout=5.0, socket_connect_timeout=3.0,
            )
            await resources.redis.ping()
            initialized.append("redis")

            logger.info("[2/8] 初始化记忆系统 (Redis)...")
            await resources.memory.initialize()
            initialized.append("memory")

            logger.info("[3/8] 预热 Embedding 模型...")
            _ = get_embedding_model()

            logger.info("[4/8] 实例化 LLM...")
            _ = get_chat_model(settings.router_model_name, settings.router_base_url, settings.router_api_key, temperature=0.0)
            _ = get_chat_model(settings.writer_model_name, settings.writer_base_url, settings.writer_api_key, temperature=0.3)
            _ = get_chat_model(settings.answer_model_name, settings.answer_base_url, settings.answer_api_key, temperature=0.3)
            _ = get_chat_model(settings.summary_model, temperature=0.1)

            logger.info("[5/8] 预热 Reranker 模型...")
            from backend.rag.reranker.reranker import get_reranker
            _ = await get_reranker()
            initialized.append("reranker")

            logger.info("[5b/8] 预热 BM25 检索器...")
            BM25Manager.get_instance().bm25
            initialized.append("bm25")

            logger.info("[5c/8] 预热混合检索器...")
            from backend.rag.retriever.retriever import get_retriever
            _ = await get_retriever()
            initialized.append("retriever")

            logger.info("[6/8] 编译图工作流...")
            checkpointer = AsyncRedisSaver(redis_url=settings.redis_url)
            await checkpointer.setup()
            try:
                dummy_config = {"configurable": {"thread_id": "__init__"}}
                await checkpointer.aput(dummy_config, {"v":1,"ts":"2024-01-01T00:00:00Z","id":"__init__","channel_values":{}}, {}, {}, "values")
            except Exception:
                pass
            self.workflow = await build_workflow(checkpointer=checkpointer)
            initialized.append("workflow")

            logger.info("[7/8] 预热 MCP 工具...")
            from backend.core.mcp import aget_cached_mcp_tools, register_mcp_tools
            resources.mcp_tools = await aget_cached_mcp_tools()
            if resources.mcp_tools:
                register_mcp_tools(resources.mcp_tools)
                logger.info(f"加载了 {len(resources.mcp_tools)} 个 MCP 工具")
            initialized.append("mcp")

            logger.info("[8/8] 健康检查...")
            self._degradation = await self._health_check(resources)
            logger.info(f"降级等级: {self._degradation}")

            self.resources = resources
            logger.info(f"Harness 启动完成 | 耗时: {time.time() - self._start_time:.1f}s")
            return self

        except Exception as e:
            logger.error(f"Harness 启动失败: {e}", exc_info=True)
            await self._rollback(initialized, resources)
            raise

    async def _health_check(self, resources: AppResources) -> int:
        failures = []
        for name, coro in [
            ("redis", resources.redis.ping()),
        ]:
            if coro:
                try:
                    await coro
                except Exception:
                    failures.append(name)
        if failures:
            logger.warning(f"健康检查失败: {failures}")
        return DegradationLevel.NONE if not failures else DegradationLevel.PARTIAL

    async def _rollback(self, initialized: list[str], resources: AppResources):
        for name in reversed(initialized):
            try:
                if name == "memory":
                    await resources.memory.close()
                elif name == "redis" and resources.redis:
                    await resources.redis.close()
            except Exception as e:
                logger.warning(f"回滚 {name} 失败: {e}")

    async def shutdown(self):
        logger.info("Harness 关闭...")
        if self.resources:
            await self.resources.bg_tasks.drain(timeout=5)
            await self.resources.memory.close()
            if self.resources.redis:
                await self.resources.redis.close()
            from backend.core.mcp import close_mcp_client
            await close_mcp_client()
        logger.info("Harness 关闭完成")

    @property
    def uptime(self) -> float:
        return time.time() - self._start_time if self._start_time else 0.0

    @property
    def degradation_level(self) -> int:
        return self._degradation

    @property
    def workflow(self) -> Optional[CompiledStateGraph]:
        return self._workflow

    @workflow.setter
    def workflow(self, value: CompiledStateGraph):
        self._workflow = value
