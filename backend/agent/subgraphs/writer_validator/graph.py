import logging
from typing import Literal
from langgraph.graph import StateGraph, START, END
from backend.agent.state import WriterSubgraphState

from .analysis import financial_writer_node
from .verification import audit_validator_node

logger = logging.getLogger(__name__)


# 异常处理节点
def inject_warning_node(state: WriterSubgraphState) -> dict:
    draft = state.get("draft", "")
    revision_number = state.get("revision_number", 0)
    audit_warning = state.get("audit_warning", "")

    logger.info("[Warning Injector] 正在向最终研报中注入免责风控提示...")

    if audit_warning:
        warning_block = audit_warning
    else:
        warning_block = (
            f"\n\n> **风控提示**：当前分析报告经过了 {revision_number} 次反复重写，"
            f"但仍有部分细节未通过系统级合规审计。为防止死循环已强制终止流程，当前文本可能存在轻微的事实偏差或格式遗漏，请人工审慎复核！"
        )

    return {"draft": draft + warning_block}


# 条件路由：分析节点路由到审计节点或异常处理节点
def route_after_writer(state: WriterSubgraphState) -> str:
    if state.get("has_system_error"):
        logger.error("[Subgraph] 检测到主笔节点发生系统级崩溃，直接短路跳过审计！")
        return "forced_end_with_warning"

    return "audit_validator"


# 条件路由：审计节点路由到异常节点或END节点或分析节点
def route_validation(state: WriterSubgraphState) -> str:
    feedback = state.get("feedback", "")
    revision_number = state.get("revision_number", 0)
    audit_warning = state.get("audit_warning", "")

    if audit_warning:
        logger.warning("[Subgraph] 检测到系统级审计异常，触发降级放行！")
        return "forced_end_with_warning"

    if not feedback or "PASS" in feedback.upper():
        logger.info("[Subgraph] 审计通过！研报终稿生成完毕。")
        return "__end__"

    if revision_number >= 3:
        logger.warning(f"[Subgraph] 达到最大修改次数 ({revision_number})，触发业务熔断！")
        return "forced_end_with_warning"

    logger.info(f"[Subgraph] 审计打回稿件 (第 {revision_number} 次修改)。打回理由: {feedback[:50]}...")
    return "financial_writer"


builder = StateGraph(WriterSubgraphState)
builder.add_node("financial_writer", financial_writer_node)
builder.add_node("audit_validator", audit_validator_node)
builder.add_node("warning_injector", inject_warning_node)

builder.add_edge(START, "financial_writer")
builder.add_conditional_edges(
    "financial_writer",
    route_after_writer,
    {
        "audit_validator": "audit_validator",           # 审计
        "forced_end_with_warning": "warning_injector"   # 告警中心
    }
)

builder.add_conditional_edges(
    "audit_validator",
    route_validation,
    {
        "financial_writer": "financial_writer",
        "__end__": END,
        "forced_end_with_warning": "warning_injector"
    }
)

builder.add_edge("warning_injector", END)

writer_validator_subgraph = builder.compile()