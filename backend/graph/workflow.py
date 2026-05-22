import asyncio
import inspect
from backend.core.logger import get_logger
from functools import wraps
from langgraph.checkpoint.redis.aio import AsyncRedisSaver
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph

from backend.graph.nodes.analyst import analyst_node
from backend.graph.nodes.answer_agent import answer_agent_node
from backend.graph.nodes.dispatcher import dispatcher_node
from backend.graph.nodes.orchestrator import orchestrator_node

from backend.graph.nodes.writer import writer_node
from backend.graph.state import AgentState
from backend.graph.nodes.researcher import researcher_node

logger = get_logger(__name__)


def node_error_boundary(node_name: str):
    def decorator(func):
        sig = inspect.signature(func)
        accepts_config = "config" in sig.parameters

        @wraps(func)
        async def wrapper(state: AgentState, config: dict = None, **kwargs) -> dict:
            try:
                if accepts_config:
                    return await func(state, config=config)
                return await func(state)
            except asyncio.TimeoutError:
                logger.error(f"[{node_name}] 执行超时")
                return _fallback_for(node_name)
            except Exception as e:
                logger.error(f"[{node_name}] 执行异常: {e}", exc_info=True)
                return _fallback_for(node_name)
        return wrapper
    return decorator


def _fallback_for(node_name: str) -> dict:
    fallbacks = {
        "orchestrator": {"next_action": "answer"},
        "dispatcher": {"next_action": "monitor"},
        "researcher": {},
        "analyst": {},
        "writer": {"report_draft": f"[{node_name}执行异常，请重试]", "needs_human_review": False},
        "human_review": {"review_status": "approved"},
        "answer_agent": {"final_output": "抱歉，处理过程中出现异常，请稍后重试。"},
    }
    return fallbacks.get(node_name, {})


async def human_review_node(state: AgentState) -> dict:
    status = state.get("review_status", "")
    attempt = state.get("writer_attempt", 0)

    if status == "approved":
        logger.info("[HumanReview] 审核通过")
        return {"needs_human_review": False}

    if status == "rejected":
        new_attempt = attempt + 1
        logger.info(f"[HumanReview] 驳回 ({new_attempt}/3)")
        return {
            "writer_attempt": new_attempt,
        }

    logger.info("[HumanReview] 等待审核中")
    return {}


def human_review_router(state: AgentState) -> str:
    status = state.get("review_status", "")
    attempt = state.get("writer_attempt", 0)

    if status == "approved":
        return "answer_agent"

    if status == "rejected":
        return "writer" if attempt < 3 else "answer_agent"

    return "answer_agent"


async def build(checkpointer: AsyncRedisSaver = None) -> CompiledStateGraph:
    builder = StateGraph(AgentState)

    builder.add_node("orchestrator", node_error_boundary("orchestrator")(orchestrator_node))
    builder.add_node("dispatcher", node_error_boundary("dispatcher")(dispatcher_node))
    builder.add_node("researcher", node_error_boundary("researcher")(researcher_node))
    builder.add_node("analyst", node_error_boundary("analyst")(analyst_node))
    builder.add_node("writer", node_error_boundary("writer")(writer_node))
    builder.add_node("human_review", node_error_boundary("human_review")(human_review_node))
    builder.add_node("answer_agent", node_error_boundary("answer_agent")(answer_agent_node))
    builder.set_entry_point("orchestrator")

    # Orchestrator: dispatch -> plan/monitor loop; answer -> generate output
    builder.add_conditional_edges(
        "orchestrator",
        lambda s: s.get("next_action", "dispatch"),
        {
            "dispatch": "dispatcher",
            "answer": "answer_agent",
        },
    )

    # Dispatcher: routes to specific agent or back to orchestrator if none ready
    builder.add_conditional_edges(
        "dispatcher",
        lambda s: s.get("next_action", "monitor"),
        {
            "retriever": "researcher",
            "analyst": "analyst",
            "writer": "writer",
            "monitor": "orchestrator",
        },
    )

    # Researcher / Analyst return to orchestrator
    builder.add_edge("researcher", "orchestrator")
    builder.add_edge("analyst", "orchestrator")

    # Writer -> HumanReview (HITL)，无数据时绕过
    def writer_router(state: AgentState) -> str:
        if state.get("writer_skip_reason"):
            return "answer_agent"
        return "human_review"

    builder.add_conditional_edges(
        "writer",
        writer_router,
        {"human_review": "human_review", "answer_agent": "answer_agent"},
    )

    # HumanReview conditional routing
    builder.add_conditional_edges(
        "human_review",
        human_review_router,
        {
            "writer": "writer",
            "answer_agent": "answer_agent",
        },
    )

    # Answer agent -> END
    builder.add_edge("answer_agent", END)

    compiled = builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review"],
    )

    logger.info("Orchestrator + Dispatcher + HumanReview 工作流编译完成")
    return compiled



