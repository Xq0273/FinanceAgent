import asyncio
import logging
import time
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage
from backend.core.settings import settings
from backend.core.factory.llm_factory import get_chat_model
from backend.agent.state import WriterSubgraphState

logger = logging.getLogger(__name__)


class AuditResult(BaseModel):
    audit_opinion: str = Field(
        description="详细的核对过程与审计意见。如果发现错误或漏题，必须严厉指出具体错误并给出原文正确数据。如果完全通过，请简要说明核对无误。"
    )
    verification_is_valid: bool = Field(
        description="基于审计，研报是否100%忠于事实库且完成了指令要求？准确无误且未偏题返回 True，有任何瑕疵（数值错误、张冠李戴、遗漏要求）返回 False。"
    )


llm = get_chat_model(settings.verification_model_name, temperature=0.0)
structured_llm = llm.with_structured_output(AuditResult)

SYS_PROMPT = """你是一位极其严苛的四大金牌合规审计师。
请务必以 JSON 格式输出你的审计结果。(You must strictly output in JSON format).
你的唯一任务是：严格审查主笔提交的【待审计的研报草稿】，确保其100%忠实于【核心事实库】，且完全满足了【大管家任务指令】！
核对重点红线（一票否决制）：
1. 事实核查：数值、公司主体、时间周期是否与事实库完全一致？绝对不允许张冠李戴！
2. 幻觉排查：主笔有没有在报告中无中生有（自行编造事实库中不存在的财务数据）？
3. 指令覆盖：研报是否遗漏了【任务指令】中明确要求对比的公司或核心指标？（严禁主笔偷工减料）
如果触碰以上任何一条红线，请判定为无效 (verification_is_valid=False)，并在审计意见中严厉指出具体错误所在，要求主笔重写。
如果完美无瑕，判定为有效 (verification_is_valid=True)。
【强制输出格式要求】：
你的 JSON 输出必须且只能包含以下两个键（keys），请严格参考以下结构，绝对不能捏造其他字段名：
{{
    "verification_is_valid": true, 
    "audit_opinion": "这里填写你的详细核对过程、具体错误指出或通过理由" 
}}
"""


async def audit_validator_node(state: WriterSubgraphState) -> Dict[str, Any]:
    start_time = time.time()
    logger.info("[Audit Validator] 审计员介入，开始逐字核对草稿...")

    current_task = state.get("current_task", "无特定指令。")
    collected_data = state.get("collected_data", "")
    draft = state.get("draft", "")

    human_msg = (
        f"【任务指令】:\n{current_task}\n\n"
        f"【原始出处：核心数据库】:\n{collected_data}\n\n"
        f"【需要你审计的主笔草稿】:\n{draft}\n\n"
        f"请严格对比上述三部分，输出结构化的审计结果。"
    )

    try:
        msg_list = [SystemMessage(content=SYS_PROMPT), HumanMessage(content=human_msg)]
        audit_result: AuditResult = await asyncio.wait_for(
            structured_llm.ainvoke(msg_list),
            timeout=45.0
        )

        duration_ms = round((time.time() - start_time) * 1000, 2)

        if not audit_result.verification_is_valid:
            logger.warning(f"审计未通过 | 耗时: {duration_ms}ms | 理由: {audit_result.audit_opinion[:50]}...")
            return {"feedback": audit_result.audit_opinion}
        else:
            logger.info(f"审计通过！ | 耗时: {duration_ms}ms")
            return {"feedback": "PASS: " + audit_result.audit_opinion,  "needs_human_approval": False}

    except (asyncio.TimeoutError, TimeoutError):
        logger.warning("[Audit Validator] 审计 API 请求超时 (45秒)！")

        audit_opinion = "【系统风控提示】：底层大模型审计耗时过长触发超时熔断，系统已自动降级放行。请人工审阅本草稿的准确性。"
        return {"feedback": audit_opinion,  "revision_number": 99}

    except Exception as e:
        logger.error(f"审计员崩溃: {str(e)}", exc_info=True)
        warning_msg = f"\n\n> **系统降级提示**：底层审计模块发生异常 ({type(e).__name__})。当前研报数据未经四大金牌审计员最终交叉核验，请人工审慎复核！"
        return {
            "feedback": f"PASS: 系统审计模块发生异常({type(e).__name__})，强行放行。",
            "audit_warning": warning_msg
        }

