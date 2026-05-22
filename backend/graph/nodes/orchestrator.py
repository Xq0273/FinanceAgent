import json
from backend.core.logger import get_logger
from typing import Dict, Any

from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel, Field

from backend.core.llm_safety import safe_llm_call
from backend.core.orchestration_guard import OrchestrationGuard
from backend.core.settings import settings

logger = get_logger(__name__)

FINANCIAL_KEYWORDS = [
    "营收", "利润", "毛利率", "净利率", "ROE", "资产", "负债",
    "现金流", "增长", "趋势", "对比", "分析", "报告", "研报",
    "年报", "财报", "指标", "ratio", "财务", "股票", "公司",
]

# ── 统一规划 Prompt ──
UNIFIED_PROMPT = """你是一个金融分析任务规划器。分析用户问题，决定是否规划执行。

输出 JSON（严格按此结构，字段名不可改动）：
{
  "confidence": 0.95,
  "plan": [
    {
      "task_id": "T1",
      "agent_type": "retriever",
      "description": "检索贵州茅台2024年年报营收数据",
      "depends_on": [],
      "expected_output": "营收具体数值及报表附注"
    }
  ]
}

规则：
- 如果用户问题是纯闲聊、自我介绍、问候、非金融问题（如"你是谁""介绍一下自己""你好""Hello"等），不需要任何规划和检索，直接返回 plan=[]。
- confidence: 0.0~1.0，查询清晰时高，模糊时低
- confidence < 0.7 时需要反问确认
- agent_type 可选值：retriever(检索数据) | analyst(分析计算) | writer(写报告)
- 每个 retriever 任务按公司+年份拆一个独立任务
- 每个 analyst 任务按分析角度拆一个独立任务
- depends_on 列出依赖的 task_id
- 无依赖的任务可以并发执行
- 最多 10 个任务
- retriever 任务不超过 2 个（检索资源有限，过多任务会导致超时）
- 仅输出 JSON，字段名严格使用 agent_type（不是 agent）"""

# ── 监控 Prompt ──
MONITOR_PROMPT = """你是一个金融分析任务的监控器。检查已完成任务的执行摘要，决定下一步。

已完成任务摘要：
{task_summaries}

当前 plan 状态：
{plan_status}

全局步数：{step_count}/{max_steps}
连续无进展：{no_progress_count}/{max_no_progress}

用户问题：{user_query}

决策规则：
0a. 用户问题不包含"详细""全面""深度""研报""分析""报告"等词，且已有足够数据（已完成 ≥1 个检索 + ≥1 个分析任务）→ {{next_action: "answer", reasoning: "简单查询已有足够数据，无需追加"}}
1. 所有任务 done/failed → {{next_action: "answer", reasoning: "全部完成"}}
2. 有 failed 关键任务（被其他任务依赖）→ 追加替代任务或标记降级
3. 连续无进展 >= 3 → {{next_action: "answer", reasoning: "无进展上限，降级回答"}}
4. 还有 pending 任务 → {{next_action: "dispatch"}}
5. 需要反问 → {{next_action: "answer", need_clarify: true, message: "..."}}

输出 JSON（严格按此结构）：
{{"next_action": "dispatch|answer", "reasoning": "...", "new_tasks": [{{"task_id": "T3", "agent_type": "retriever", "description": "具体描述", "depends_on": [], "expected_output": "预期产出"}}]}}
注意：new_tasks 中每项必须是 JSON 对象（包含 task_id, agent_type, description, depends_on, expected_output），不是字符串。"""


class TaskSpec(BaseModel):
    task_id: str = Field(default="", description="任务ID")
    agent_type: str = Field(description="任务类型: retriever | analyst | writer")
    description: str = Field(default="", description="任务描述")
    depends_on: list[str] = Field(default=[], description="依赖的 task_id 列表")
    expected_output: str = Field(default="", description="预期输出描述")


class InitialPlan(BaseModel):
    confidence: float = Field(ge=0.0, le=1.0, description="查询清晰度")
    plan: list[TaskSpec] = Field(description="执行计划任务列表")


class MonitorDecision(BaseModel):
    next_action: str = Field(description="dispatch 继续执行 | answer 回答用户")
    new_tasks: list[TaskSpec] = Field(default=[], description="需追加的新任务")
    need_clarify: bool = Field(default=False, description="是否需要反问用户")
    message: str = Field(default="", description="反问时的提示文案")


async def _analyze_and_plan(query: str, memory: str) -> tuple[list[dict], float]:
    messages = [SystemMessage(content=UNIFIED_PROMPT)]
    if memory:
        messages.append(SystemMessage(content=f"用户历史记忆：\n{memory}"))
    messages.append(HumanMessage(content=query))

    try:
        result = await safe_llm_call(
            messages=messages,
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            output_schema=InitialPlan,
        )
        plan = _normalize_plan([t.model_dump() for t in result.plan])
        return plan, result.confidence
    except Exception as e:
        logger.warning(f"[Orchestrator] 分析规划失败: {e}")
        fallback = [{"task_id": "T1", "agent_type": "retriever",
                     "description": f"检索{query}",
                     "depends_on": [], "expected_output": "",
                     "status": "pending"}]
        return fallback, 0.0


def _normalize_plan(plan: list[dict]) -> list[dict]:
    for t in plan:
        t.setdefault("status", "pending")
        t.setdefault("depends_on", [])
        t.setdefault("expected_output", "")
    return plan


def has_financial_terms(query: str) -> bool:
    return any(kw in query for kw in FINANCIAL_KEYWORDS)


def fast_chat_bypass(query: str) -> bool:
    return len(query) < 10 and not has_financial_terms(query)


async def orchestrator_node(state: Dict[str, Any]) -> Dict[str, Any]:
    query = state.get("user_query", "")
    memory_context = state.get("memory_context", "")
    plan = state.get("plan", [])

    # ── 首次进入：统一分析 + 规划 ──
    if not plan:
        if fast_chat_bypass(query):
            logger.info(f"[Orchestrator] 入口预检查跳过: {query}")
            return {
                "next_action": "answer",
                "messages": [HumanMessage(content="用户问候，简单回复即可。回复: 您好！有什么金融问题我可以帮您？")],
            }

        plan, confidence = await _analyze_and_plan(query, memory_context)
        logger.info(f"[Orchestrator] 规划完成 | 任务数={len(plan)} 置信度={confidence:.2f}")

        # 规划器返回空 plan → 直接回答（简单查询/非金融问题）
        if not plan:
            logger.info(f"[Orchestrator] 无需规划，直接回答")
            return {
                "next_action": "answer",
                "awaiting_user_response": False,
            }

        if confidence < 0.5:
            return {
                "plan": plan,
                "next_action": "answer",
                "awaiting_user_response": True,
            }

        return {
            "plan": plan,
            "next_action": "dispatch",
            "step_count": 0,
            "no_progress_count": 0,
            "replan_count": 0,
        }

    # ── 后续循环：监控 ──
    step_count = state.get("step_count", 0)     # 工作流总执行步数
    no_progress_count = state.get("no_progress_count", 0)   # 连续无进展步数
    replan_count = state.get("replan_count", 0)             # 重规划次数

    # 防止死循环
    new_task_count = sum(1 for t in plan if t.get("status") == "done")
    # 当前已完成的任务数量对比上一轮完成数量
    if new_task_count <= state.get("_prev_done_count", 0):
        no_progress_count += 1
    else:
        no_progress_count = 0

    guard = OrchestrationGuard()
    guard_result = guard.check({
        "step_count": step_count,
        "no_progress_count": no_progress_count,
        "replan_count": replan_count,
        "plan": plan,
    })
    if guard_result.action == "force_terminate":
        logger.warning(f"[Orchestrator] 守护器触发终止: {guard_result.reason}")
        return {
            "plan": plan,
            "next_action": "answer",
            "step_count": step_count + 1,
            "no_progress_count": no_progress_count,
            "replan_count": replan_count,
            "guard_triggered": guard_result.reason,
        }
    task_summaries = _build_task_summary(plan)
    plan_status = json.dumps([{"id": t["task_id"], "status": t["status"],
                               "agent_type": t["agent_type"]} for t in plan], ensure_ascii=False)

    monitor_msg = [
        SystemMessage(content=MONITOR_PROMPT.format(
            task_summaries=task_summaries or "（无）",
            plan_status=plan_status,
            step_count=step_count,
            max_steps=20,
            no_progress_count=no_progress_count,
            max_no_progress=3,
            user_query=state.get("user_query", ""),
        )),
        HumanMessage(content="请分析当前状态并决定下一步"),
    ]
    try:
        decision = await safe_llm_call(
            messages=monitor_msg,
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            output_schema=MonitorDecision,
            max_retries=2,
        )
    except Exception as e:
        logger.warning(f"[Orchestrator] 监控决策失败: {e}")
        all_done = all(t["status"] in ("done", "failed") for t in plan)
        decision = MonitorDecision(next_action="answer" if all_done else "dispatch")

    next_action = decision.next_action
    new_tasks = [t.model_dump() for t in decision.new_tasks]

    # 追加 LLM 决策的新任务
    if new_tasks:
        plan = _append_tasks(plan, new_tasks)
        replan_count += 1

    logger.info(f"[Orchestrator] 监控决策: {next_action} | 步数={step_count} | 无进展={no_progress_count}")

    out = {
        "plan": plan,
        "next_action": next_action,
        "step_count": step_count + 1,
        "no_progress_count": no_progress_count,
        "replan_count": replan_count,
        "_prev_done_count": new_task_count,
    }
    if decision.need_clarify:
        out["awaiting_user_response"] = True
        out["clarify_message"] = decision.message
    return out


def _append_tasks(plan: list, new_tasks: list) -> list:
    if not new_tasks:
        return plan
    max_id = max((int(t["task_id"][1:]) for t in plan if t["task_id"].startswith("T")), default=0)
    plan = list(plan)
    for i, nt in enumerate(new_tasks):
        nt["task_id"] = f"T{max_id + 1 + i}"
        nt.setdefault("status", "pending")
        plan.append(nt)
    return plan


def _build_task_summary(plan: list[dict]) -> str:
    lines = []
    for t in plan:
        tid = t.get("task_id", "?")
        status = t.get("status", "?")
        agent = t.get("agent_type", "?")
        summary = t.get("summary", "")[:100]
        lines.append(f"  {tid} [{agent}] status={status}: {summary}")
    return "\n".join(lines)
