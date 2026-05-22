import asyncio
import json
from backend.core.logger import get_logger
from typing import Dict, Any, Optional

from langchain_core.messages import SystemMessage, HumanMessage

from backend.core.llm_safety import safe_llm_call
from backend.core.settings import settings
from backend.core.exceptions import ToolException
from backend.core.tool_proxy import invoke_tool_or_raise
from backend.graph.tools.calculate_metrics import (
    calculate_metrics_tool,
    dupont_analysis_tool,
)
from backend.graph.tools.industry_benchmark import query_industry_benchmark_tool

logger = get_logger(__name__)

ANALYZE_PROMPT = """你是一位资深财务分析师。请基于以下计算结果，撰写分析结论。

计算结果：
{calculation_results}

任务描述：{task_description}

要求：
1. 先给出核心结论
2. 逐项分析关键指标含义和规律
3. 发现异常信号必须明确指出
4. 有行业对标数据时做横向比较
5. 数值引用来源标记 [来源:N]
6. 自由发挥，无需固定格式"""

FALLBACK_PROMPT = """你是一位资深财务分析师。以下是一些财报文本片段。

文本片段：
{chunks}

任务描述：{task_description}

请基于以上文本，给出你能找到的任何有用财务信息。如果数据不足以支撑分析，请诚实说明数据缺口，不要编造数据。"""

EXTRACT_PROMPT = """你是一个金融数据分析助手。从以下财报文本中提取财务数据，并根据需要调用工具。

任务描述：{task_description}

文本片段：
{chunks}

可用的工具：
- calculate_metrics_tool：传入原始科目值，计算比率指标
- dupont_analysis_tool：杜邦分析
- query_industry_benchmark_tool：查询行业基准值（支持的行业: 白酒、银行、新能源、医药、房地产、科技、汽车）

如果找到足够的财务数据，调用一个或多个工具。如果数据不足以调用任何工具，直接输出说明。"""

TOOL_MAP = {
    "calculate_metrics_tool": calculate_metrics_tool,
    "dupont_analysis_tool": dupont_analysis_tool,
    "query_industry_benchmark_tool": query_industry_benchmark_tool,
}


async def analyst_node(state: Dict[str, Any]) -> Dict[str, Any]:
    tasks = state.get("current_tasks", [])
    if not tasks:
        single = state.get("current_task", {})
        if single.get("task_id", ""):
            tasks = [single]
    if not tasks:
        logger.info("[Analyst] 无当前任务，跳过")
        return {}

    logger.info(f"[Analyst] 开始并行执行 {len(tasks)} 个任务")
    results = await asyncio.gather(
        *[_execute_one(state, t) for t in tasks], return_exceptions=True,
    )

    merged_analysis = dict(state.get("analysis_data", {}))
    plan_copy = list(state.get("plan", []))

    for i, r in enumerate(results):
        tid = tasks[i]["task_id"]
        if isinstance(r, Exception):
            logger.error(f"[Analyst] 任务 {tid} 异常: {r}")
            for t in plan_copy:
                if t["task_id"] == tid:
                    t.update({"status": "failed", "summary": f"执行异常: {r}", "analysis": {}, "analysis_text": ""})
            continue
        if isinstance(r, dict):
            if "analysis_data" in r:
                merged_analysis = _merge_analysis_data(merged_analysis, r["analysis_data"])
            if "task_data" in r:
                for t in plan_copy:
                    if t["task_id"] == tid:
                        t.update(r["task_data"])
                        break

    return {"analysis_data": merged_analysis, "plan": plan_copy}


async def _execute_one(state: Dict[str, Any], task: dict) -> Dict[str, Any]:
    task_id = task.get("task_id", "")
    if not task_id:
        return {}

    logger.info(f"[Analyst] 开始执行 {task_id} | {task.get('description','')[:60]}")

    chunks = await _get_input_chunks(state, task)
    if not chunks:
        return {"task_data": {"status": "failed", "summary": "无可用检索数据", "analysis": {}, "analysis_text": ""}}

    tool_results, tool_errors = await _try_extract(chunks, task)
    analysis = await _analyze(task, tool_results, chunks, tool_errors)

    if tool_errors and not tool_results:
        error_summary = "; ".join(tool_errors)
        return {"task_data": {"status": "failed", "summary": f"工具执行异常: {error_summary}", "analysis": {}, "analysis_text": analysis}}

    return _build_output(task_id, tool_results, analysis)


async def _try_extract(chunks: list[dict], task: dict) -> tuple[dict[str, dict], list[str]]:
    desc = task.get("description", "")
    chunks_text = "\n---\n".join(
        f"[来源:{c.get('source','?')}] {c.get('text','')}" for c in chunks[:10]
    )
    msg = [
        SystemMessage(content=EXTRACT_PROMPT.format(task_description=desc, chunks=chunks_text)),
        HumanMessage(content="提取财务数据"),
    ]
    try:
        response = await safe_llm_call(
            messages=msg,
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            tools=[calculate_metrics_tool, dupont_analysis_tool, query_industry_benchmark_tool],
            max_retries=2,
        )
        if not hasattr(response, 'tool_calls') or not response.tool_calls:
            return {}, []

        tasks = []
        for tc in response.tool_calls:
            name = tc.get("name", "") if isinstance(tc, dict) else tc.name
            args = tc.get("args", {}) if isinstance(tc, dict) else tc.args
            func = TOOL_MAP.get(name)
            if func:
                tasks.append(_safe_invoke(func, name, args))

        if not tasks:
            return {}, []

        raw_results = await asyncio.gather(*tasks, return_exceptions=True)
        results = {}
        errors = []
        for i, tc in enumerate(response.tool_calls):
            name = tc.get("name", "") if isinstance(tc, dict) else tc.name
            raw = raw_results[i] if i < len(raw_results) else None
            if raw and isinstance(raw, tuple):
                data, error = raw
                if error:
                    errors.append(f"{name}: {error}")
                    continue
                if data:
                    results[name] = data
                    logger.info(f"[Analyst] {name} 执行成功")
        return results, errors
    except Exception as e:
        logger.warning(f"[Analyst] 工具提取异常: {e}")
        return {}, []


async def _analyze(task: dict, tool_results: dict, chunks: list[dict], tool_errors: list[str] = None) -> str:
    if tool_results:
        data = json.dumps(tool_results, ensure_ascii=False, indent=2)
        if tool_errors:
            data += f"\n\n工具执行异常：\n" + "\n".join(tool_errors)
        prompt = ANALYZE_PROMPT.format(calculation_results=data, task_description=task.get("description", ""))
        user_msg = "请分析以上数据"
    else:
        chunks_text = "\n---\n".join(
            f"[来源:{c.get('source','?')}] {c.get('text','')}" for c in chunks[:10]
        )
        if tool_errors:
            chunks_text += f"\n\n本轮无有效工具计算结果。工具执行异常：\n" + "\n".join(tool_errors)
        prompt = FALLBACK_PROMPT.format(chunks=chunks_text, task_description=task.get("description", ""))
        user_msg = "分析以上文本"

    try:
        resp = await safe_llm_call(
            messages=[SystemMessage(content=prompt), HumanMessage(content=user_msg)],
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            model_kwargs={"temperature": 0.3},
            max_retries=2,
        )
        return resp.content.strip()
    except Exception as e:
        logger.warning(f"[Analyst] 分析生成异常: {e}")
        return ""


def _build_output(task_id: str, tool_results: dict, analysis: str) -> dict:
    calc_data = tool_results.get("calculate_metrics_tool", {})
    dupont_data = tool_results.get("dupont_analysis_tool", {})
    has_calc = bool(calc_data)
    has_dupont = bool(dupont_data)

    company = calc_data.get("company") or dupont_data.get("company") or ""
    year = calc_data.get("year") or dupont_data.get("year")

    analysis_entry = {"metrics": calc_data.get("metrics", {}) if has_calc else {}, "analysis_text": analysis}
    if has_dupont:
        analysis_entry["dupont"] = dupont_data
    if "query_industry_benchmark_tool" in tool_results:
        analysis_entry["benchmark"] = tool_results["query_industry_benchmark_tool"]

    new_analysis: dict = {}
    if company:
        y_str = str(year) if year else ""
        new_analysis[company] = {y_str: analysis_entry} if y_str else analysis_entry

    has_output = has_calc or bool(analysis)
    status = "done" if has_output else "failed"
    result = {"analysis_data": new_analysis, "task_data": {
        "status": status,
        "summary": f"分析{company or '?'} {year or '?'}" + (
            f"，指标数:{len(calc_data.get('metrics',{}))}" if has_calc else "，纯文本（无结构化提取）"
        ),
        "analysis_text": analysis,
    }}
    logger.info(f"[Analyst] 完成 | task={task_id} status={status} 分析={len(analysis)}字")
    return result


async def _get_input_chunks(state: dict, task: dict) -> list[dict]:
    plan = state.get("plan", [])
    for dep_id in task.get("depends_on", []):
        dep = next((t for t in plan if t["task_id"] == dep_id), {})
        chunks = dep.get("data", {}).get("contexts", [])
        if chunks:
            return chunks
    for company_data in state.get("research_data", {}).values():
        for year_data in company_data.values():
            chunks = year_data.get("chunks", [])
            if chunks:
                return chunks
    return []


async def _safe_invoke(tool_func, name: str, kwargs: dict, timeout: float = 30.0) -> tuple[Optional[str], Optional[str]]:
    try:
        result = await invoke_tool_or_raise(tool_func, name, kwargs, task_id="unknown", timeout=timeout)
        return result, None
    except ToolException as e:
        logger.warning(f"[Analyst] {name}: {e.detail}")
        return None, e.detail


def _merge_analysis_data(existing: dict, new_data: dict) -> dict:
    result = {c: dict(years) for c, years in existing.items()}
    for company, years in new_data.items():
        if company not in result:
            result[company] = {}
        if isinstance(years, dict):
            for y_str, data in years.items():
                if y_str not in result[company]:
                    result[company][y_str] = {}
                result[company][y_str].update(data)
        else:
            result[company].update(years)
    return result
