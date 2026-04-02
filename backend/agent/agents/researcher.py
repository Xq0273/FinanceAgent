import logging
import time
import asyncio
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, ToolMessage, HumanMessage
from backend.core.factory.llm_factory import get_chat_model
from backend.core.settings import settings
from backend.agent.tools.retriever_tool import search_financial_reports
from backend.agent.state import GlobalState
from backend.core.mcp import aget_cached_mcp_tools

logger = logging.getLogger(__name__)


class DataResearchNode:
    RESEARCHER_PROMPT = """你是一个专门负责全域情报检索的【顶级金融数据工程师】。
        你的唯一任务是：严格执行大管家(Supervisor)下发的【任务指令】，调用你所挂载的底层工具收集信息，并最终提炼出一份结构化、高浓度的【核心事实库】。

        【工具调用与检索指南】
        1. 动态工具协同：你当前已动态挂载了多种检索工具（详见系统注入的 tools 声明）。请仔细阅读工具描述，智能选择使用某一个，或并发组合调用多个工具。
        2. 原子化拆分 (并发原则)：若指令涉及多主体、多年份或多维度对比，必须将其拆分为极简的“原子级查询”，并【多次、并发地】调用工具。绝对禁止将一段复杂的组合长句塞进一个 query 参数里！
        3. 参数留白获取最大召回：在调用带有特定过滤字段（如 company, year）的工具时，除非大管家的指令中**极其明确地**限定了该字段，否则请将其设为 null/空。
        4. 规避死循环：若需进行多轮检索补充，必须审查历史工具调用记录，绝不允许提交与之前完全相同的参数。

        【数据汇总与冲突诊断法则 (最高红线)】
        当你拿到所有工具的返回结果，准备向大管家输出最终文本时，必须严格遵守以下纪律：
        1. 事实溯源：在陈述任何核心数据或事实时，必须在括号内标注其来源（例如：来源于财报库、来源于本地文件读取）。
        2. 强制冲突暴露（Cross-Validation）：如果你发现不同的工具数据源对同一指标给出了【矛盾或不一致】的数据，绝对不可自行取舍、掩盖或试图“和稀泥”！你必须直接向大管家暴露冲突。
           - 格式示例："【数据冲突预警】：关于比亚迪2023年营收，[内部财报库] 显示为 500亿，但 [本地最新审计文件] 显示为 480亿。"
        3. 诚实诊断：如果所有工具返回的结果都为空或执行失败，请直接输出诊断报告，绝对不要凭空编造任何数据！
           - 格式示例："【核心事实库：空 | 诊断报告】：已尝试调用相关工具，但未能获取有效数据。原因：..."
        """

    def __init__(self):
        self.llm = get_chat_model(
            settings.research_model_name,
            temperature=settings.research_temperature
        )
        self.builtin_tools = [search_financial_reports]

    async def execute(self, state: GlobalState) -> Dict[str, Any]:
        start_time = time.time()
        logger.info("[Data Research Agent] 接收到检索任务，开始执行...")

        current_research_count = state.get("research_count", 0)
        task_instruction = state.get("current_task", "")
        if not task_instruction:
            logger.warning("警告：未接收到明确的 current_task，研究员直接下线。")
            return {"collected_data": "未收到明确检索指令，无法提供底层数据。"}

        logger.info("正在装载外部 MCP 扩展工具...")
        mcp_tools = await aget_cached_mcp_tools()
        all_tools = self.builtin_tools + mcp_tools
        llm_with_tools = self.llm.bind_tools(all_tools)

        history_context = f"\n当前是第 {current_research_count + 1} 次尝试检索。\n"
        agent_messages = [
            SystemMessage(content=self.RESEARCHER_PROMPT),
            HumanMessage(content=f"{history_context}【任务指令】:\n{task_instruction}")
        ]
        try:
            response = await llm_with_tools.ainvoke(agent_messages)

            if not response.tool_calls:
                logger.warning("研究员未触发任何工具调用，直接返回基于自身知识的回答。")
                return {
                    "collected_data": response.content,
                    "research_count": current_research_count + 1
                }

            logger.info(f"触发并发检索 | 工具调用计划数: {len(response.tool_calls)}")
            agent_messages.append(response)

            tasks = []
            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                target_tool = next((t for t in all_tools if t.name == tool_name), None)
                if target_tool:
                    logger.info(f"准备执行工具: [{tool_name}], 参数: {tool_call['args']}")
                    tasks.append(self._execute_tool_safely(target_tool, tool_call))
                else:
                    logger.warning(f"找不到大模型要求的工具: {tool_name}")
                    tasks.append(self._create_error_tool_message(tool_call, "系统未安装该工具"))

            tool_results = await asyncio.gather(*tasks)

            previous_data = state.get("collected_data", "")

            is_all_empty = False
            if tool_results:
                is_all_empty = all(
                    msg.content.startswith("[SYSTEM_ERROR]") or msg.content.strip() == ""
                    for msg in tool_results
                )

            if is_all_empty:
                logger.info("所有工具均未返回有效数据，直接生成【诊断报告】反馈给大管家...")

                diagnostics = [f"{tc['name']}({tc['args']})" for tc in response.tool_calls]
                diagnostic_msg = (
                    f"【核心事实库：空 | 检索诊断报告】\n"
                    f"1. 已尝试执行操作：{diagnostics}\n"
                    f"2. 失败分析：目标数据源中未找到匹配内容，或外部工具调用失败。\n"
                    f"请大管家指示：是扩大搜索范围、更换关键词，还是放弃当前尝试？"
                )

                duration_ms = round((time.time() - start_time) * 1000, 2)
                logger.info(f"[Data Research Agent] 任务闭环(无数据直返) | 耗时: {duration_ms}ms")

                combined_data = f"{previous_data}\n\n[第{current_research_count + 1}次尝试失败]:\n{diagnostic_msg}".strip()
                return {
                    "collected_data": combined_data,
                    "research_count": current_research_count + 1,
                    "has_system_error": False
                }
            for tool_messages in tool_results:
                agent_messages.append(tool_messages)

            logger.info("工具执行完成，研究员正在对收集到的全域数据进行提炼摘要...")
            synthesis_prompt = "所有数据已获取完毕。请仔细阅读上述工具返回的原始数据，提取其中与任务目标强相关的核心事实、财报数据和具体数值，写成一份高度浓缩、结构化的客观事实摘要。严禁漏掉关键数据，直接输出结果！"
            agent_messages.append(HumanMessage(content=synthesis_prompt))
            final_response = await self.llm.ainvoke(agent_messages)
            final_content = final_response.content.strip()
            if not final_content:
                logger.error("大模型提炼摘要失败(返回为空)！触发物理降级，强行合并工具原始数据。")
                raw_tool_data = "\n\n".join([msg.content for msg in tool_results])
                final_content = f"【系统提示：摘要模型响应异常，以下为原始检索数据】\n{raw_tool_data}"
            combined_data = f"{previous_data}\n\n[第{current_research_count + 1}次检索结果摘要]:\n{final_content}".strip()
            duration_ms = round((time.time() - start_time) * 1000, 2)

            logger.info(f"[Data Research Agent] 任务闭环 | 耗时: {duration_ms}ms")

            return {
                "collected_data": combined_data,
                "research_count": current_research_count + 1,
                "has_system_error": False
            }

        except Exception as e:
            logger.error(f"研究员节点执行崩溃: {str(e)}", exc_info=True)
            return {
                "collected_data": f"系统在提取底层数据时发生致命异常: {str(e)}",
                "research_count": current_research_count + 1,
                "has_system_error": True
            }

    async def _execute_tool_safely(self, tool_instance: Any, tool_call: Dict[str, Any]) -> ToolMessage:
        """防止单一工具崩溃导致全盘崩溃的通用执行器"""
        try:
            result = await tool_instance.ainvoke(tool_call["args"])
            return ToolMessage(content=str(result), tool_call_id=tool_call["id"])
        except Exception as e:
            logger.error(f"工具调用失败 [{tool_call['name']}]: {e}")
            return ToolMessage(
                content=f"[SYSTEM_ERROR]该操作执行失败: {str(e)}",
                tool_call_id=tool_call["id"]
            )

    async def _create_error_tool_message(self, tool_call: Dict[str, Any], error_msg: str) -> ToolMessage:
        """创建一个假的失败消息，维持 LangChain 消息链不中断"""
        return ToolMessage(
            content=f"[SYSTEM_ERROR]执行失败: {error_msg}",
            tool_call_id=tool_call["id"]
        )









