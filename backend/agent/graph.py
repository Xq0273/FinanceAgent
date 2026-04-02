import logging
import time
from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.redis.aio import AsyncRedisSaver

from backend.agent.state import GlobalState
from backend.agent.agents.supervisor import SupervisorNode
from backend.agent.agents.researcher import DataResearchNode
from backend.agent.agents.direct import DirectResponseNode
from backend.agent.subgraphs.writer_validator.graph import writer_validator_subgraph
from backend.core.settings import settings

logger = logging.getLogger(__name__)


class AgentWorkflow:
    def __init__(self):
        self.supervisor_node = SupervisorNode()
        self.researcher_node = DataResearchNode()
        self.direct_response_node = DirectResponseNode()

    async def call_writer_subgraph(self, state: GlobalState) -> Dict[str, Any]:
        logger.info("[Gateway] 将任务移交【编辑部沙盒】处理...")

        subgraph_input = {
            "collected_data": state.get("collected_data", ""),
            "long_term_preferences": state.get("long_term_preferences", ""),
            "current_task": state.get("current_task", "请基于当前事实库撰写深度研报。"),
            "needs_human_approval": state.get("needs_human_approval", True),
            "revision_number": 0,
            "feedback": ""
        }

        subgraph_result = await writer_validator_subgraph.ainvoke(subgraph_input)

        logger.info("[Gateway] 【编辑部沙盒】处理完毕，已拿到最终研报草稿！")
        return {
            "final_report": subgraph_result.get("draft", ""),
            "needs_human_approval": subgraph_result.get("needs_human_approval")
        }

    def human_approval_node(self, state: GlobalState) -> Dict[str, Any]:
        """人类审核节点（HITL）"""
        logger.info("[HITL] 用户已审批通过，最终研报即将交付！")
        return {}

# 条件路由：监督节点路由到检索节点或撰写节点或结束
    def supervisor_router(self, state: GlobalState) -> Literal["data_researcher", "writer_subgraph", "direct_response","exit"]:
        next_node = state.get("next_node", "FINISH")
        research_count = state.get("research_count", 0)

        # 映射决策到具体的 Node 名称
        if next_node == "DataResearchAgent":
            return "data_researcher"
        elif next_node == "WriterSubgraph":
            return "writer_subgraph"
        elif next_node == "DirectResponseNode":
            return "direct_response"
        else:
            logger.warning(f"检测到未知的 next_node: {next_node}，强制结束工作流。")
            return "exit"

# 条件路由：检索节点路由到监督节点或结束
    def research_router(self, state: GlobalState) -> Literal["supervisor", "exit"]:
        """
        在研究员下场后进行物理审查，强制切断死循环或处理系统崩溃。
        """
        if state.get("has_system_error"):
            logger.critical("[Circuit Breaker] 检测到检索器底层代码崩溃，强制终止工作流！")
            return "exit"

        research_count = state.get("research_count", 0)
        if research_count >= 2:
            logger.warning(f"[Circuit Breaker] 已达到最大检索次数({research_count})，强制返回大管家做最后总结。")
            return "supervisor"

        return "supervisor"

# 条件路由：审计节点路由到人工审核或结束
    def post_writer_router(self, state: GlobalState) -> Literal["human_approval", "exit"]:
        if state.get("needs_human_approval", True):
            logger.warning("检测到研报存在瑕疵，流转至人工审批节点挂起。")
            return "human_approval"
        else:
            logger.info("内部审计完美通过，无需人工介入，直接发布！")
            return "exit"

    async def build(self, checkpointer: AsyncRedisSaver = None) -> CompiledStateGraph:
        workflow = StateGraph(GlobalState)

        # 注册节点
        workflow.add_node("supervisor", self.supervisor_node.execute)
        workflow.add_node("data_researcher", self.researcher_node.execute)
        workflow.add_node("writer_subgraph", self.call_writer_subgraph)
        workflow.add_node("direct_response", self.direct_response_node.execute)
        workflow.add_node("human_approval", self.human_approval_node)

        # 设置入口
        workflow.add_edge(START, "supervisor")

        workflow.add_conditional_edges(
            "supervisor",
            self.supervisor_router,
            {
                "data_researcher": "data_researcher",
                "writer_subgraph": "writer_subgraph",
                "direct_response": "direct_response",
                "exit": END
            }
        )

        workflow.add_conditional_edges(
            "data_researcher",
            self.research_router,
            {
                "supervisor": "supervisor",
                "exit": END
            }
        )
        workflow.add_edge("direct_response", END)

        workflow.add_conditional_edges(
            "writer_subgraph",
            self.post_writer_router,
            {
                "human_approval": "human_approval",  # 审批
                "exit": END  # 直接结束
            }
        )

        workflow.add_edge("human_approval", END)

        compiled = workflow.compile(
            checkpointer=checkpointer,
            interrupt_before=["human_approval"]
        )

        logger.info(f"多智能体工作流编译完成 | Redis Checkpoint启用: {checkpointer is not None}")
        return compiled


async def get_workflow(checkpointer) -> CompiledStateGraph:
    workflow = AgentWorkflow()
    return await workflow.build(checkpointer=checkpointer)


async def get_checkpointer() -> AsyncRedisSaver:
    return AsyncRedisSaver.from_conn_string(settings.redis_url)