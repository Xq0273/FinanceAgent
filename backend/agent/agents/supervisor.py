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
            "读取、遍历本地电脑的文件系统 (如 D盘、C盘等目录文件)",
            "实时互联网搜索获取最新资讯"
        ]
    },
    "WriterSubgraph": {
        "description": "撰写与排版部。负责将杂乱的数据整理成高质量、结构化的长篇报告。",
        "capabilities": [
            "金融研报格式专业排版",
            "多维度数据对比分析与长文本生成"
        ]
    }
}

'''
@tool
def route_to_agent(
        reasoning: str,
        next_node: Literal["DataResearchAgent", "WriterSubgraph"],
        task_instruction: str
):
    """
    当用户需要查询财务数据、读取本地文件、写研报等复杂任务时，必须调用此工具将任务路由给专业部门。

    参数说明:
    - reasoning: 一句话解释路由决策（例如：'需读取本地财报文件，派发给研究员'，'事实已备齐，交由撰写组排版'）。
    - next_node: 下一步要唤起的部门名称。只能是 "DataResearchAgent" 或 "WriterSubgraph"。
    - task_instruction: 极度明确的单步任务目标。必须完成上下文指代消解（如把'那家公司'替换为具体名字）。注意：只提核心需求，绝对不要干涉下游部门具体使用什么工具！
    """
    pass
'''


class SupervisorDecision(BaseModel):
    reasoning: str = Field(
        description="一句话解释路由决策（例如：'需读取本地文件，派发给研究员'，'事实已备齐，直接回复'）。"
    )
    next_node: Literal["DataResearchAgent", "WriterSubgraph", "FINISH"] = Field(
        description="下一步要唤起的部门。FINISH 代表直接结束本轮对话并将结果呈现给用户。"
    )
    direct_response: Optional[str] = Field(
        default=None,
        description="【仅当 next_node 为 FINISH 时填写】直接回复给用户的话。若是交卷，请把最终报告写在这里。"
    )
    task_instruction: Optional[str] = Field(
        default=None,
        description="【仅当派发给下游部门时填写】极度明确的单步任务目标。必须完成上下文指代消解（如把'那家公司'替换为具体名字）。"
                    "注意：只提核心需求，绝对不要干涉下游部门具体使用什么工具！"
    )


class SupervisorNode:
    SUPERVISOR_PROMPT = """你是一个具备实体感知能力的【多智能体中枢操作系统 (Multi-Agent OS Brain)】。
    你的唯一职责是：分析用户的原始意图，结合当前系统的上下文状态，精准调度下游的专业节点。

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
    - **触发条件**：【核心事实库】已经收集完毕，且用户要求生成长篇幅、多维度的正式分析报告。

    #### 路由 C: 闭环并回复 (`next_node`: "FINISH")
    - **触发条件 1（日常闲聊）**：用户只是打招呼或表达情绪。
    - **触发条件 2（简单问答）**：事实库已建立，且用户只是问一个简单的事实（无需长篇大论）。
    - **触发条件 3（无能为力）**：`research_count` >= 2，且事实库依然无有效数据。必须强行终止，在 `direct_response` 中向用户坦白未查到。

    ---
    ### 绝对不可触碰的红线
    1. **死循环熔断**：一旦 `research_count` >= 2，严禁再次唤起 DataResearchAgent！
    2. **禁止幻觉**：严禁凭空编造任何财报数据或本地文件内容。
    3. **极简目标原则**：在向下游下达 `task_instruction` 时，必须100%忠实于用户的原始颗粒度！用户问什么，你就派发什么目标，不要自行脑补扩展维度。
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
            preview = (collected_data[:500] + "...") if len(collected_data) > 500 else collected_data
            collected_data_status = f"已建立。数据摘要：\n{preview}"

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
            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[Supervisor] 决策完成 | 耗时: {duration_ms}ms | 下一步: {decision.next_node}")
            logger.info(f"[Supervisor] 思考过程: {decision.reasoning}")

            if decision.next_node == "FINISH":
                response_text = decision.direct_response or "系统已完成处理。"
                return {
                    "messages": [AIMessage(content=response_text)],
                    "next_node": "FINISH",
                    "research_count": 0
                }
            else:
                logger.info(f"[Supervisor] 下一步指令: {decision.task_instruction}")
                return {
                    "next_node": decision.next_node,
                    "current_task": decision.task_instruction
                }
        except asyncio.TimeoutError:
            logger.error("监督者智能体 API 请求超时 (12秒未响应)！触发强制兜底...")
            return {
                "messages": [AIMessage(
                    content="抱歉，系统大脑思考超时了。不过经过两轮检索，我们确实没有在数据库中找到该公司的相关信息。")],
                "next_node": "FINISH",
                "research_count": 0
            }

        except Exception as e:
            logger.error(f"监督者智能体路由异常：{str(e)}", exc_info=True)
            current_count = state.get("research_count", 0)
            return self._fallback_routing(query, current_count)

    def _fallback_routing(self, query: str, research_count: int) -> Dict[str, Any]:
        logger.warning("触发监督者智能体备用路由规则兜底")
        if research_count > 0:
            return {
                "messages": [AIMessage(
                    content="抱歉，系统大脑当前遇到严重的网络或服务异常，暂时无法处理您的复杂请求，请稍后重试。")],
                "next_node": "FINISH"
            }
        calc_keywords = ["计算", "增长", "率", "同比", "环比", "财报", "利润", "营收", "对比"]

        if any(kw in query for kw in calc_keywords):
            return {"next_node": "DataResearchAgent", "research_count": research_count + 1}
        else:
            return {
                "messages": [AIMessage(content="系统开小差了，请稍后重试。")],
                "next_node": "FINISH",
            }


'''
class SupervisorNode:
    SUPERVISOR_PROMPT = """你是一个具备实体感知能力的【多智能体中枢操作系统 (Multi-Agent OS Brain)】。
    你的唯一职责是：分析用户的原始意图，结合当前系统的上下文状态，精准调度下游的专业节点。不要试图自己去完美解决所有问题，你只是一个无情的交通指挥员。

    ### 你的物理边界与下属部门花名册
    {agent_directory_text}
    *注意：当用户要求访问本地文件或网络数据时，你必须自信地将任务路由给对应的部门，绝对不要宣称“我无法访问”。*

    ---
    ### 当前系统实时状态 (STATE)
    - 近期会话总结: {short_term_summary}
    - 用户长期偏好: {long_term_preferences}
    - 核心事实库状态: {collected_data_status} 
    - 检索重试次数: [{research_count}] 次
    - 是否已有研报草稿: {has_final_report}

    ---
    ### 核心路由决策树 (Decision Tree)

    根据上述 STATE，你必须严格执行以下行为之一：

    #### 行为 A: 调用 `route_to_agent` 工具进行派发
    - **派发给 [DataResearchAgent]**：当【核心事实库】为空或缺失关键信息，且用户需要外部客观事实、财报数据或本地文件时。
    - **派发给 [WriterSubgraph]**：当【核心事实库】已经收集完毕，且用户明确要求生成长篇幅、排版精美的正式分析报告时。

    #### 行为 B: 拒绝使用工具，直接输出自然语言回复
    - **场景 1（闲聊/打招呼）**：用户没有提出具体的数据查询或分析需求。
    - **场景 2（简单问答）**：用户询问的是一个简单事实（如某公司成立时间），且该事实已经存在于【核心事实库】中。

    ---
    ### 系统最高优先级覆盖指令 (CRITICAL OVERRIDE) 
    在做出最终决策前，你必须进行最后一次安全检查。以下红线规则拥有最高执行权重，无视上方任何逻辑：

    1. **绝对熔断机制**：检查当前的 [检索重试次数]。如果该数值 `>= 2`，这意味着底层情报局已陷入困境。**你被剥夺调用 `route_to_agent` 工具的权利！** 此时，你必须强制采用【行为 B】，利用现有的【核心事实库】尽你所能直接回复用户。如果实在没数据，直接向用户坦白“经过多轮检索，未能获取有效信息”。
    2. **零幻觉容忍**：严禁凭空编造任何财报数据、财务指标或本地文件内容。不知道就说不知道。
    """

    def __init__(self):
        self.llm = get_chat_model(settings.supervisor_model_name, temperature=settings.supervisor_temperature)
        self.supervisor_llm = self.llm.bind_tools([route_to_agent])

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
            preview = (collected_data[:500] + "...") if len(collected_data) > 500 else collected_data
            collected_data_status = f"已建立。数据摘要：\n{preview}"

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

            async def _stream_and_collect():
                full_response = None
                async for chunk in self.supervisor_llm.astream(agent_messages):
                    if full_response is None:
                        full_response = chunk
                    else:
                        full_response += chunk
                return full_response

            response = await asyncio.wait_for(_stream_and_collect(), timeout=12.0)
            duration_ms = round((time.time() - start_time) * 1000, 2)

            if response.tool_calls:
                tool_call = response.tool_calls[0]
                args = tool_call["args"]
                next_node = args.get("next_node")
                task_instruction = args.get("task_instruction")

                logger.info(f"[Supervisor] 决策完成 | 耗时: {duration_ms}ms | 下一步: {next_node}")
                logger.info(f"[Supervisor] 下一步指令: {task_instruction}")

                if next_node == "DataResearchAgent" and research_count >= 3:
                    logger.warning(f"[物理拦截] Supervisor 试图发起第 {research_count + 1} 次检索！触发智能降级。")

                    fallback_prompt = f"""
                                    用户原始问题：{query}

                                    目前系统已搜集到的所有数据摘要：
                                    {collected_data}

                                    ---
                                    指令：由于检索次数已达上限，请你立刻停止寻找新数据。
                                    请直接根据上述已有数据，尽可能回答用户的问题。
                                    - 如果是简单事实问题，请直接给出答案。
                                    - 如果数据中实在没有确切答案，请诚实地告诉用户“经过多轮深度检索，未能找到确切数据”，并附上一些已有数据中的相关高价值信息。
                                    - 绝对不要生成虚假数据，直接输出对用户的最终回复即可。
                                    """

                    fallback_response = await self.llm.ainvoke([HumanMessage(content=fallback_prompt)])

                    logger.info("[Supervisor] 已通过智能降级生成最终回复，强制结束流程。")

                    return {
                        "messages": [fallback_response],
                        "next_node": "FINISH",
                        "research_count": 0
                    }

                return {
                    "next_node": next_node,
                    "current_task": task_instruction
                }
            else:

                logger.info(f"[Supervisor] 决策完成 | 耗时: {duration_ms}ms | 直接回复用户")
                return {
                    "messages": [response],
                    "next_node": "FINISH",
                    "research_count": 0
                }

        except asyncio.TimeoutError:
            logger.error("监督者智能体 API 请求超时 (12秒未响应)！触发强制兜底...")
            return {
                "messages": [AIMessage(
                    content="抱歉，系统大脑思考超时了。不过经过两轮检索，我们确实没有在数据库中找到该公司的相关信息。")],
                "next_node": "FINISH",
                "research_count": 0
            }

        except Exception as e:
            logger.error(f"监督者智能体路由异常：{str(e)}", exc_info=True)
            return self._fallback_routing(query)

    def _fallback_routing(self, query: str) -> Dict[str, Any]:
        logger.warning("触发监督者智能体备用路由规则兜底")
        calc_keywords = ["计算", "增长", "率", "同比", "环比", "财报", "利润", "营收", "对比"]

        if any(kw in query for kw in calc_keywords):
            # 默认去查数据
            return {"next_node": "DataResearchAgent"}
        else:
            return {
                "messages": [AIMessage(content="系统开小差了，请稍后重试。")],
                "next_node": "FINISH",
                "research_count": 0
            }
'''