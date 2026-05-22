import asyncio
import json
from backend.core.logger import get_logger
import re
from typing import Dict, Any

from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel, Field

from backend.core.llm_safety import safe_llm_call
from backend.core.settings import settings
from backend.core.exceptions import ToolException
from backend.core.tool_proxy import invoke_tool_or_raise
from backend.graph.tools.search_reports import search_reports_tool
from backend.graph.tools.web_search import web_search_tool

logger = get_logger(__name__)

QUERY_PLANNER_PROMPT = """你是一个金融数据检索规划专家。根据给定的检索任务，生成检索计划。

任务描述：{task_description}
预期输出：{expected_output}

输出 JSON（严格按此结构）：
{{
  "company": "贵州茅台",
  "year": 2024,
  "queries": [
    {{
      "id": "q1",
      "type": "rag",
      "query": "贵州茅台 2024 营业收入 净利润 总资产",
      "filters": {{"company": "贵州茅台", "year": "2024"}}
    }}
  ]
}}

规则：
- company/year 从任务描述中提取
- year 为整数，如 2024（不是字符串）
- queries 中每条 query 应包含公司名+年份+具体指标
- 多条查询时使用不同关键词组合以增加召回
- queries 不超过 2 条（检索资源有限，过多查询会导致超时）
- type 固定为 "rag"
- 仅输出 JSON"""


async def researcher_node(state: Dict[str, Any]) -> Dict[str, Any]:
    tasks = state.get("current_tasks", [])
    if not tasks:
        single = state.get("current_task", {})
        if single.get("task_id", ""):
            tasks = [single]

    if not tasks:
        logger.info("[Researcher] 无当前任务，跳过")
        return {}

    logger.info(f"[Researcher] 开始并行执行 {len(tasks)} 个任务")

    results = await asyncio.gather(
        *[_execute_one_task(state, t) for t in tasks],
        return_exceptions=True,
    )

    merged_research = dict(state.get("research_data", {}))
    plan_copy = list(state.get("plan", []))

    for i, r in enumerate(results):
        tid = tasks[i]["task_id"]
        if isinstance(r, Exception):
            logger.error(f"[Researcher] 任务 {tid} 异常: {r}")
            for t in plan_copy:
                if t["task_id"] == tid:
                    t.update({
                        "status": "failed",
                        "summary": f"执行异常: {r}",
                    })
            continue
        if isinstance(r, dict):
            if "research_data" in r:
                merged_research = _merge_research_data(merged_research, r["research_data"])
            if "task_data" in r:
                for t in plan_copy:
                    if t["task_id"] == tid:
                        t.update(r["task_data"])
                        break

    result: dict = {"research_data": merged_research, "plan": plan_copy}
    return result


async def _execute_one_task(state: Dict[str, Any], task: dict) -> Dict[str, Any]:
    task_id = task.get("task_id", "")
    if not task_id:
        return {}

    logger.info(f"[Researcher] 开始执行 {task_id} | {task.get('description','')[:60]}")

    plan = await _query_planner(task)
    company = plan.get("company", "")
    year = plan.get("year", "")
    queries = plan.get("queries", [])

    if not queries:
        logger.warning("[Researcher] 查询规划为空")
        return _empty_result(task_id)

    logger.info(f"[Researcher] 规划 | 公司={company} 年份={year} 查询数={len(queries)}")

    raw_results = await _execute_queries(queries, task_id=task_id)
    chunks, sources = _merge_raw_results(raw_results)

    if not chunks:
        errors = []
        for r in raw_results:
            if isinstance(r, Exception):
                errors.append(str(r))
            elif isinstance(r, dict) and r.get("error"):
                errors.append(r["error"])
        if errors:
            return {"task_data": {"status": "failed", "summary": f"全部检索失败: {'; '.join(errors[:3])}"}}

    logger.info(f"[Researcher] 检索完成 | 公司={company} 年份={year} 片段数={len(chunks)} 来源数={len(sources)}")

    return _build_output(
        state=state, task_id=task_id, company=company, year=year,
        chunks=chunks, sources=list(sources),
    )


class SearchQuery(BaseModel):
    id: str = Field(default="q1", description="查询ID，如 q1/q2")
    type: str = Field(default="rag", description="查询类型，当前固定为 rag")
    query: str = Field(description="检索关键词")
    filters: dict = Field(default={}, description="过滤条件，如 {company, year}")


class QueryPlan(BaseModel):
    company: str = Field(default="", description="公司名")
    year: int | str = Field(default="", description="年份")
    queries: list[SearchQuery] = Field(default=[], description="检索查询列表")


#  阶段一：查询规划
async def _query_planner(task: dict) -> dict:
    desc = task.get("description", "")
    expected = task.get("expected_output", "")
    msg = [
        SystemMessage(content=QUERY_PLANNER_PROMPT.format(
            task_description=desc, expected_output=expected,
        )),
        HumanMessage(content=desc),
    ]
    try:
        result = await safe_llm_call(
            messages=msg,
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            output_schema=QueryPlan,
            max_retries=2,
        )
        return result.model_dump()
    except Exception as e:
        logger.warning(f"[Researcher] 查询规划异常: {e}")
        return {
            "company": _extract_company_from_desc(desc),
            "year": _extract_year_from_desc(desc),
            "queries": [{"id": "q1", "type": "rag", "query": desc, "filters": {}}],
        }


def _extract_company_from_desc(desc: str) -> str:
    for kw in ["贵州茅台", "茅台", "五粮液", "腾讯", "阿里巴巴", "宁德时代"]:
        if kw in desc:
            return kw
    return ""


def _extract_year_from_desc(desc: str) -> int:
    m = re.search(r"(20\d{2})", desc)
    return int(m.group(1)) if m else 0


#  阶段二：并发执行
async def _execute_queries(queries: list[dict], task_id: str = "") -> list:
    tasks = []
    for q in queries:
        filters = q.get("filters", {})
        tasks.append(_safe_search(
            query=q.get("query", ""),
            company=filters.get("company"),
            year=filters.get("year"),
            task_id=task_id,
        ))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # RAG 全部返回 0 片段时，降级到网络搜索
    has_data = any(isinstance(r, dict) and r.get("chunks") for r in results)
    if not has_data and queries:
        first_query = queries[0].get("query", "")
        logger.info(f"[Researcher] RAG 无结果，降级到网络搜索 | 查询: {first_query[:50]}...")
        try:
            web_raw = await web_search_tool.ainvoke({"query": first_query, "max_results": 5})
            web_text = web_raw if isinstance(web_raw, str) else json.dumps(web_raw, ensure_ascii=False)
            fallback_chunk = {
                "text": web_text,
                "file_name": "web_search",
                "company": "",
                "year": "",
                "page_numbers": "",
                "hierarchy": "",
                "caption": "",
            }
            for r in results:
                if isinstance(r, dict) and not r.get("chunks"):
                    r["chunks"] = [fallback_chunk]
                    break
        except Exception as e:
            logger.warning(f"[Researcher] 网络搜索降级失败: {e}")

    return results


async def _safe_search(query: str, company: str = None, year: str = None,
                       task_id: str = "") -> dict:
    kwargs = {"query": query, "top_k": 5}
    if company:
        kwargs["company"] = company
    if year:
        kwargs["year"] = int(year)
    try:
        chunks = await invoke_tool_or_raise(
            search_reports_tool, "search_reports", kwargs,
            task_id=task_id, timeout=30.0,
        )
        return {"chunks": chunks, "source": _source_name(company, year)}
    except ToolException as e:
        logger.warning(f"[Researcher] 检索异常 [{e.error_type}]: {e.detail}")
        return {"chunks": [], "source": _source_name(company, year), "error": e.detail}


def _source_name(company: str = None, year=None) -> str:
    parts = ["RAG"]
    if company:
        parts.append(str(company))
    if year:
        parts.append(str(year))
    return "/".join(parts)


#  阶段三：聚合 + 结构化提取 + 自检
def _merge_raw_results(raw_results: list) -> tuple[list[dict], set[str]]:
    all_chunks: list[dict] = []
    all_sources: set[str] = set()
    seen_texts: set[str] = set()

    for r in raw_results:
        if isinstance(r, Exception):
            continue
        chunks = r.get("chunks", [])
        src = r.get("source", "")
        if src:
            all_sources.add(src)
        for c in chunks:
            key = c.get("text", "")[:100]
            if key not in seen_texts:
                seen_texts.add(key)
                all_chunks.append(c)
    return all_chunks, all_sources


def _build_output(
    state: dict, task_id: str, company: str, year,
    chunks: list[dict], sources: list[str],
) -> dict:
    research_update = {}
    if company and year and chunks:
        research_update.setdefault(company, {})[str(year)] = {
            "chunks": chunks, "sources": sources,
        }
    merged_research = _merge_research_data(state.get("research_data", {}), research_update)

    task_entry = {
        "status": "done" if chunks else "failed", "agent_type": "retriever",
        "summary": f"检索{company or '?'} {year or '?'}，获取{len(chunks)}个片段",
        "data": {
            "contexts": chunks[:5],
        },
    }

    return {"research_data": merged_research, "task_data": task_entry}


def _empty_result(task_id: str) -> dict:
    return {
        "task_data": {
            "status": "failed",
            "summary": "查询规划为空",
        }
    }


def _merge_research_data(existing: dict, new_data: dict) -> dict:
    result = {c: {y: dict(d) for y, d in years.items()} for c, years in existing.items()}
    for company, years in new_data.items():
        if company not in result:
            result[company] = {}
        for year_str, data in years.items():
            if year_str not in result[company]:
                result[company][year_str] = {"chunks": [], "sources": []}
            existing_texts = {c["text"][:100] for c in result[company][year_str]["chunks"]}
            for chunk in data.get("chunks", []):
                if chunk["text"][:100] not in existing_texts:
                    result[company][year_str]["chunks"].append(chunk)
            for src in data.get("sources", []):
                if src not in result[company][year_str]["sources"]:
                    result[company][year_str]["sources"].append(src)
    return result
