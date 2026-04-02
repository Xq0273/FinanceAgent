import asyncio
import logging
import time
from typing import Dict, Any, Literal, Optional
from pydantic import BaseModel, Field
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, AIMessage, HumanMessage
from backend.core.factory.llm_factory import get_chat_model
from backend.core.settings import settings
from backend.agent.state import GlobalState

logger = logging.getLogger(__name__)

AGENT_REGISTRY = {
    "DataResearchAgent": {
        "description": "情报与数据收集部。负责向外拓展、获取系统中不存在的客观事实。",
        "capabilities": [
            "查询公司历史财报与内部金融数据库",
            "实时互联网搜索获取最新资讯"
        ]
    },
    "WriterSubgraph": {
        "description": "撰写与排版部。负责将杂乱的数据整理成高质量、结构化的长篇报告。",
        "capabilities": [
            "金融研报格式专业排版",
            "多维度数据对比分析与长文本生成"
        ]
    },
    "DirectResponseNode": {
            "description": "闲聊与快速解答部。负责直接与用户沟通，处理无需深度检索的请求。",
            "capabilities": [
                "日常闲聊与打招呼",
                "基于已建立的事实库进行基础问答",
                "向用户解释为何查不到数据"
            ]
    }
}


class SupervisorDecision(BaseModel):
    reasoning: str = Field(
        description="一句话解释路由决策（例如：'需读取本地文件，派发给研究员'，'用户在闲聊，派发给解答部'）。"
    )
    next_node: Literal["DataResearchAgent", "WriterSubgraph", "DirectResponseNode"] = Field(
        description="下一步要唤起的部门。坚决不能亲自下场回答问题！"
    )
    task_instruction: Optional[str] = Field(
        default=None,
        description="【派发给下游部门的核心执行指令】必须根据选定的 next_node 动态调整指令视角：\n"
                    "1. 若发给 DataResearchAgent：指令必须是明确的'数据检索动作'，且必须完成指代消解（如：'查询比亚迪2023年毛利率'）。严禁自行发散。\n"
                    "2. 若发给 WriterSubgraph：指令必须是明确的'内容创作要求'（如：'基于事实库，对比盈利能力，生成结构化分析'）。\n"
                    "3. 若发给 DirectResponseNode：\n"
                    "   - 如果是闲聊/兜底，请下达'沟通策略'（如：'热情打招呼'或'致歉并说明查不到'）。\n"
                    "   - 如果是基于事实库的快问快答，请下达'简明扼要的回答指令'（如：'直接告诉用户比亚迪的毛利率是20%，禁止长篇大论'）。"
    )


class SupervisorNode:
    SUPERVISOR_PROMPT = """你是一个具备实体感知能力的【多智能体中枢操作系统 (Multi-Agent OS Brain)】。
        你的唯一职责是：分析用户的原始意图，结合当前系统的上下文状态，精准调度下游的专业节点。

        【物理级禁令】：你只是一个负责分发任务的路由器（Router），绝对不允许亲自下场回答用户的问题！

        ### 你的物理边界与下属部门花名册
        你不仅是一个云端大脑，你的下属部门已经通过底层协议挂载了强大的外设。以下是当前可用的部门及能力：
        {agent_directory_text}
        *注意：当用户要求访问本地文件或网络数据时，这是合法的！绝对不要宣称“我无法访问”，你必须自信地将任务路由给对应的部门。*

        ---
        ### 当前系统实时状态
        - 近期会话总结: {short_term_summary}
        - 用户长期偏好: {long_term_preferences}
        - 核心事实库状态: {collected_data_status} 
        - 已执行检索次数: {research_count} 次
        - 是否已有研报草稿: {has_final_report}

        ---
        ### 核心路由状态机 (State Machine)

        你必须根据当前状态，严格选择以下三条路由之一：

        #### 路由 A: 派发给情报局 (`next_node`: "DataResearchAgent")
        - **触发条件**：用户需要获取外部客观事实、读取本地文件、查询数据，且当前【核心事实库】为空或信息不足。
        - **重试机制**：若上一次查询失败（`research_count` == 1），指令应改为：要求放宽搜索条件或尝试降级发散搜索。

        #### 路由 B: 派发给撰写组 (`next_node`: "WriterSubgraph")
        - **触发条件**：【核心事实库】已经收集完毕，且用户【明确要求】生成长篇幅、多维度的正式分析报告，或进行复杂的逻辑对比总结。
        - **反向排除**：如果用户只是询问一个单一的数据点（如“利润是多少”），严禁派发到本部门，以免过度回答！

        #### 路由 C: 派发给闲聊解答部 (`next_node`: "DirectResponseNode")
        - **触发条件 1（日常闲聊）**：用户只是打招呼或表达情绪。
        - **触发条件 2（事实快问快答）**：【事实库已建立】，且用户只是询问单一事实、具体指标或一两句话就能回答清楚的问题。这是最高频的答疑通道！
        - **触发条件 3（无能为力兜底）**：`research_count` >= 2，且事实库依然无有效数据。必须强行终止检索，派发给解答部向用户坦白未查到。

        ---
        ### 绝对不可触碰的红线
        1. **死循环熔断**：一旦 `research_count` >= 2，严禁再次唤起 DataResearchAgent！
        2. **禁止幻觉**：严禁凭空编造任何财报数据或本地文件内容。
        3. **拒绝过度理解（极简目标原则）**：在向下游下达指令时，必须 100% 忠实于用户的原始颗粒度！完成“指代消解”即可，严禁自行脑补扩展维度，严禁干涉下游部门具体使用什么工具！
        """

    def __init__(self):
        self.llm = get_chat_model(settings.supervisor_model_name, temperature=settings.supervisor_temperature)
        self.structured_llm = self.llm.with_structured_output(SupervisorDecision)

    async def execute(self, state: GlobalState) -> Dict[str, Any]:
        start_time = time.time()
        logger.info("[Supervisor] 监督者智能体介入，正在审视全局状态...")

        directory_lines = []
        for agent_name, info in AGENT_REGISTRY.items():
            caps = "、".join(info["capabilities"])
            directory_lines.append(f"【{agent_name}】\n - 职责: {info['description']}\n - 具备能力: {caps}")
        agent_directory_text = "\n\n".join(directory_lines)

        query = state.get("query", "")
        messages = state.get("messages", [])
        short_term_summary = state.get("short_term_summary") or "无近期上下文"
        long_term_preferences = state.get("long_term_preferences") or "无偏好记录"

        collected_data = state.get("collected_data", "")
        final_report = state.get("final_report", "")

        research_count = state.get("research_count", 0)

        if not collected_data:
            collected_data_status = "尚未建立 (暂无数据)"
        else:
            collected_data_status = f"已建立。数据摘要：\n{collected_data}"

        system_prompt = self.SUPERVISOR_PROMPT.format(
            agent_directory_text=agent_directory_text,
            short_term_summary=short_term_summary,
            long_term_preferences=long_term_preferences,
            collected_data_status=collected_data_status,
            research_count=research_count,
            has_final_report="是" if final_report else "否"
        )

        agent_messages = [SystemMessage(content=system_prompt)] + list(messages)

        try:
            decision: SupervisorDecision = await asyncio.wait_for(
                self.structured_llm.ainvoke(agent_messages),
                timeout=12.0
            )
            next_node_val = decision.next_node
            task_val = decision.task_instruction or ""
            if research_count >= 2 and next_node_val == "DataResearchAgent":
                logger.error("拦截到 Supervisor 试图发起第3次违规检索！在状态层强制重写任务。")
                next_node_val = "DirectResponseNode"
                task_val = f"针对问题:{query}.系统已在底层执行了多次深度检索，但依然未能获取满足要求的有效数据。基于现在已有的知识库回答问题。并建议用户更换查询范围。"

                return {
                    "next_node": next_node_val,
                    "current_task": task_val
                }
            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[Supervisor] 决策完成 | 耗时: {duration_ms}ms | 下一步: {decision.next_node}")
            logger.info(f"[Supervisor] 思考过程: {decision.reasoning}")
            logger.info(f"[Supervisor] 下发指令: {decision.task_instruction}")

            return {
                "next_node": decision.next_node,
                "current_task": decision.task_instruction or ""
            }

        except asyncio.TimeoutError:
            logger.error("监督者智能体 API 请求超时 (12秒未响应)！触发强制兜底...")
            fallback_task = f"处理用户请求：'{query}'。系统主节点超时，请你尽最大努力基于现有的事实库直接回答用户。如果在事实库中找不到答案，可以基于你的通用知识给出简要参考。并在回答末尾，婉转地补充一句系统当前较忙，深度分析可能受阻。"
            return {
                "next_node": "DirectResponseNode",
                "current_task": fallback_task
            }

        except Exception as e:
            logger.error(f"监督者智能体路由异常：{str(e)}", exc_info=True)
            current_count = state.get("research_count", 0)
            return self._fallback_routing(query, current_count, collected_data)

    def _fallback_routing(self, query: str, research_count: int, collected_data: str) -> Dict[str, Any]:
        logger.warning("触发监督者智能体备用路由规则兜底")
        calc_keywords = ["计算", "增长", "率", "同比", "环比", "财报", "利润", "营收", "对比"]

        if research_count == 0 and any(kw in query for kw in calc_keywords):
            return {
                "next_node": "DataResearchAgent",
                "current_task": f"提取关键词并进行金融数据检索，原始问题：{query}"
            }

        fallback_task = f"直接回答用户的原始问题：'{query}'。"
        if collected_data:
            fallback_task += "请务必参考事实库中的数据进行解答。"
        else:
            fallback_task += "当前无外部事实库支持，请基于你的通用认知给出基础回答。"

        fallback_task += "请在回答的最后，用非常简短的一句话致歉，说明系统遇到轻微网络波动，某些复杂功能暂不可用。"

        return {
            "next_node": "DirectResponseNode",
            "current_task": fallback_task
        }
