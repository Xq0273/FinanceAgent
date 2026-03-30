import logging
import time
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage
from backend.core.settings import settings
from backend.core.factory.llm_factory import get_chat_model
from backend.agent.state import WriterSubgraphState

logger = logging.getLogger(__name__)


class FinancialMetric(BaseModel):
    company: str = Field(description="公司或主体名称，如'比亚迪'")
    metric_name: str = Field(description="具体的财务指标名称，如'毛利率'")
    value: str = Field(description="指标的具体数值及单位，如'21.5%'")
    year_or_period: str = Field(description="所属年份或财报周期，如'2023年'")


class AnalysisResult(BaseModel):
    logic_chain: str = Field(description="得出结论的详细逻辑推理过程（思维链）。")
    calculations: str = Field(description="基于提取数据的具体计算过程或对比结果。")
    extracted_data: List[FinancialMetric] = Field(description="从原文中提取出的核心数值指标列表")
    final_report_draft: str = Field(description="综合上述所有推理，根据用户要求写成的一篇连贯的分析报告正文。")


llm = get_chat_model(settings.analysis_model_name, temperature=0.0)
structured_llm = llm.with_structured_output(AnalysisResult)

SYS_PROMPT = """你是一个严谨的财务精算师兼首席分析师。请基于提供的【核心事实库】，执行以下任务：
1. 严格遵循【任务指令】中要求的分析主题、格式和基调。
2. 准确提取核心财务指标。如果涉及多公司，必须精准对齐。
3. 进行深度归因分析与逻辑推理。
4. 撰写一份结构清晰、数据详实的研报草稿。
绝对红线：
- 切勿张冠李戴，确保数据与公司严格对应。
- 如果事实库中没有相关的数字，提取时请明确填写"未提及"，绝不允许自行编造（幻觉）！
"""


async def financial_writer_node(state: WriterSubgraphState) -> Dict[str, Any]:
    start_time = time.time()
    logger.info("[Financial Writer] 财务主笔开始起草研报...")

    collected_data = state.get("collected_data", "未获取到有效的底层事实数据。")
    feedback = state.get("feedback", "")
    revision_number = state.get("revision_number", 0)

    current_task = state.get("current_task", "请对提供的数据进行深度财务分析与总结。")

    if feedback and revision_number > 0:
        logger.warning(f"主笔收到审计员打回意见，开始第 {revision_number} 次重写！")
        human_msg = (
            f"【任务指令】: {current_task}\n\n"
            f"【核心事实库】:\n{collected_data}\n\n"
            f"警告：你上一次的分析未能通过审计！\n"
            f"四大金牌审计员指出的致命错误是：【{feedback}】\n\n"
            f"请仔细阅读底层数据，深刻反思并纠正上述错误，重新输出正确的结构化分析及研报草稿："
        )

    else:
        human_msg = (
            f"【任务指令】: {current_task}\n\n"
            f"【核心事实库】:\n{collected_data}\n\n"
            f"请严格按照指令要求，开始你的深度推演与研报撰写工作："
        )

    try:
        msg_list = [SystemMessage(content=SYS_PROMPT), HumanMessage(content=human_msg)]
        result: AnalysisResult = await structured_llm.ainvoke(msg_list)

        draft_content = result.final_report_draft

        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(f"主笔交稿 | 耗时: {duration_ms}ms")

        return {
            "draft": draft_content,
            "revision_number": revision_number + 1
        }

    except Exception as e:
        logger.error(f"主笔起草崩溃: {str(e)}", exc_info=True)
        warning_msg = f"\n\n> **系统降级提示**：主笔起草节点发生底层链路异常 ({type(e).__name__})，未能生成有效研报，流程已被迫中断。"

        return {
            "draft": "由于系统异常，研报生成失败。",
            "has_system_error": True,
            "audit_warning": warning_msg,
        }



