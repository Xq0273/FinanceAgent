from backend.core.logger import get_logger
from langchain_core.messages import SystemMessage, HumanMessage

from backend.core.llm_safety import safe_llm_call, safe_llm_stream
from backend.core.settings import settings

logger = get_logger(__name__)

SIMPLE_QA_PROMPT = """你是一个金融问答助手。根据以下检索数据，直接回答用户问题。

检索数据：
{materials}

用户记忆偏好：{preferences}

要求：
- 优先使用表格展示关键指标
- 每个数值引用来源标记 [来源:N]
- 数据不足时诚实说明，禁止编造
- 语言简洁专业"""

ANALYSIS_PROMPT = """你是一个金融分析助手。根据以下分析结果和原始数据，生成分析型回答。

分析结果：
{materials}

要求：
- 先给核心结论
- 用表格展示关键指标
- 附上分析解读
- 有行业对标时做横向比较
- 关键数字 **加粗**"""

REPORT_RESULT_PROMPT = """你是一个金融研报助手。

{status_message}

{report_content}

{extra_hint}"""

CLARIFICATION_PROMPT = """你是一个金融助手。用户的问题不够明确，需要澄清。

原始问题：{query}
已识别信息：{context}

生成一句友好的追问，引导用户补充以下信息中的缺失项：
- 具体公司名
- 年份
- 具体指标

尽量用封闭式提问（如"您是想要：1）盈利能力分析 2）风险分析？"），列出 2-3 个选项。
回复简短，1-2句话。"""

DEGRADED_PROMPT = """你是一个金融助手。当前系统无法完成完整分析，请基于以下已有信息回答。

已有信息：
{materials}

要求：
- 文首说明"当前无法完成完整分析，以下为基于已有信息的部分结果"
- 展示已有数据，引用来源标记 [来源:N]
- 建议用户稍后重试或输入更具体的问题
- 语气友好、诚实
- 禁止编造数据"""

ULTIMATE_FALLBACK = "抱歉，我暂时无法回答您的问题。请稍后重试或输入更具体的问题，例如'贵州茅台2024年营收是多少？'"


async def answer_agent_node(state: dict) -> dict:
    mode = _detect_mode(state)
    logger.info(f"[AnswerAgent] 模式={mode}")

    if mode == "report_result" and state.get("review_status") == "approved":
        content = _finalize_content(state.get("report_draft", ""))
        result: dict = {
            "final_output": content,
            "awaiting_user_response": False,
        }
        logger.info(f"[AnswerAgent] 审核通过直接返回 | 长度={len(content)}")
        return result

    materials = _gather_materials(state)
    report_draft = state.get("report_draft", "")

    prompt = _select_prompt(mode)
    content = await _safe_generate(prompt, state, materials, mode, report_draft)

    content = _finalize_content(content)

    result: dict = {
        "final_output": content,
        "awaiting_user_response": False,
    }

    logger.info(f"[AnswerAgent] 输出完成 | mode={mode} | 长度={len(content)}")
    return result


def _detect_mode(state: dict) -> str:
    if state.get("awaiting_user_response"):
        return "clarification"

    review_status = state.get("review_status", "")

    if review_status == "approved":
        return "report_result"
    if review_status == "rejected" and state.get("writer_attempt", 0) >= 3:
        return "report_result"

    if state.get("writer_skip_reason") == "no_data":
        return "degraded"

    if state.get("report_draft"):
        return "report_result"

    if state.get("analysis_data"):
        return "analysis"

    if state.get("research_data"):
        return "simple_qa"

    return "degraded"


def _gather_materials(state: dict) -> str:
    parts = []
    analysis = state.get("analysis_data")
    research = state.get("research_data")

    if analysis:
        parts.append("=== 分析结果 ===\n" + _format_analysis(analysis))
    if research:
        parts.append("=== 检索数据 ===\n" + _format_research(research))
    if not parts:
        parts.append(_format_plan_summary(state))

    return "\n\n".join(parts)


def _format_analysis(analysis_data: dict) -> str:
    lines = []
    total_len = 0
    for company, years in analysis_data.items():
        for year_str, data in years.items():
            if not isinstance(data, dict):
                continue
            metrics = data.get("metrics", {})
            analysis_text = data.get("analysis_text", "")
            line = f"【{company} {year_str}】"
            if metrics:
                items = [f"{k}={v}" for k, v in metrics.items() if v is not None]
                line += "\n指标: " + " | ".join(items[:8])
            if analysis_text:
                line += "\n分析: " + analysis_text[:600]
            lines.append(line)
            total_len = sum(len(l) for l in lines)
            if total_len > 3000:
                lines.append("（分析数据较长，已截断）")
                break
        if total_len > 3000:
            break
    return "\n\n".join(lines) if lines else "（无分析数据）"


def _format_research(research_data: dict) -> str:
    lines = []
    total_len = 0
    for company, years in research_data.items():
        for year_str, data in years.items():
            metrics = data.get("metrics", {})
            chunks = data.get("chunks", [])
            sources = data.get("sources", [])

            line = f"【{company} {year_str}】"
            if metrics:
                items = [f"{k}={v}" for k, v in metrics.items() if v is not None]
                line += "\n指标: " + " | ".join(items[:8])
            if chunks:
                for i, c in enumerate(chunks[:3]):
                    line += f"\n[来源:{c.get('source','?')}] {c.get('text','')[:200]}"
            elif sources:
                line += f"\n来源: {', '.join(sources[:2])}"
            lines.append(line)
            total_len = sum(len(l) for l in lines)
            if total_len > 4000:
                lines.append("（检索数据较长，已截断）")
                break
        if total_len > 4000:
            break
    return "\n\n".join(lines) if lines else "（无检索数据）"


def _format_plan_summary(state: dict) -> str:
    parts = []
    for t in state.get("plan", []):
        if t.get("status") == "done":
            tid = t.get("task_id", "?")
            agent = t.get("agent_type", "?")
            summary = t.get("summary", "")[:200]
            interp = t.get("analysis_text", "")
            parts.append(f"[{tid}][{agent}] {summary}")
            if interp:
                parts.append(f"解读: {interp[:300]}")
    ctx = state.get("memory_context", "")
    if ctx:
        parts.append(f"[用户偏好] {ctx[:200]}")
    return "\n".join(parts) if parts else "（无可用素材）"


def _select_prompt(mode: str) -> str:
    prompts = {
        "simple_qa": SIMPLE_QA_PROMPT,
        "analysis": ANALYSIS_PROMPT,
        "report_result": REPORT_RESULT_PROMPT,
        "clarification": CLARIFICATION_PROMPT,
        "degraded": DEGRADED_PROMPT,
    }
    return prompts.get(mode, DEGRADED_PROMPT)


def _report_status_parts(state: dict, report_draft: str) -> dict:
    review_status = state.get("review_status", "")
    attempt = state.get("writer_attempt", 0)

    if review_status == "approved":
        return {
            "status_message": "研报已通过审核，以下是完整报告。",
            "report_content": report_draft,
            "extra_hint": "",
        }

    if review_status == "rejected" or attempt >= 3:
        materials = _gather_materials(state)
        return {
            "status_message": "完整研报未通过审核，以下为分析要点。",
            "report_content": materials,
            "extra_hint": "文首说明完整研报未通过审核，以下为分析要点。提取最关键的 3-5 个核心结论。",
        }

    draft_meta = state.get("draft_metadata", {})
    title = draft_meta.get("title", "财务分析报告")
    sections = draft_meta.get("sections", [])
    return {
        "status_message": "研报已生成，等待审核。审核通过后将自动推送。",
        "report_content": f"报告标题：{title}\n章节：{', '.join(sections)}",
        "extra_hint": "告知用户报告已生成，进入审核流程。语气专业、安抚。",
    }


async def _safe_generate(prompt: str, state: dict, materials: str, mode: str, report_draft: str) -> str:
    query = state.get("user_query", "")
    preferences = state.get("memory_context", "")
    ctx = state.get("clarify_message", "") or "{}"

    kwargs = {
        "query": query,
        "materials": materials,
        "preferences": preferences or "无",
        "context": ctx,
    }

    if mode == "report_result":
        kwargs.update(_report_status_parts(state, report_draft))
    else:
        kwargs.setdefault("status_message", "")
        kwargs.setdefault("report_content", report_draft)
        kwargs.setdefault("extra_hint", "")

    try:
        if mode == "report_result":
            resp = await safe_llm_call(
                messages=[
                    SystemMessage(content=prompt.format(**kwargs)),
                    HumanMessage(content=query or "请生成回答"),
                ],
                model_name=settings.answer_model_name,
                base_url=settings.answer_base_url,
                api_key=settings.answer_api_key,
                model_kwargs={"temperature": 0.3},
                max_retries=2,
            )
            return resp.content.strip()

        resp_text = await safe_llm_stream(
            messages=[
                SystemMessage(content=prompt.format(**kwargs)),
                HumanMessage(content=query or "请生成回答"),
            ],
            model_name=settings.answer_model_name,
            base_url=settings.answer_base_url,
            api_key=settings.answer_api_key,
            model_kwargs={"temperature": 0.3},
            max_retries=2,
        )
        return resp_text.strip()
    except Exception as e:
        logger.warning(f"[AnswerAgent] LLM 生成失败 ({mode}): {e}")
        return _rule_template_fallback(mode, state, materials)


def _rule_template_fallback(mode: str, state: dict, materials: str) -> str:
    research_data = state.get("research_data", {})

    if mode == "simple_qa" and research_data:
        return _build_metric_table(research_data)

    if mode == "clarification":
        return "请问您想了解哪家公司的财务数据？请提供公司名称和年份。"

    if mode == "report_result":
        if state.get("analysis_data"):
            return _build_metric_table(research_data) + "\n\n---\n完整研报正在审核中，以上为关键指标概览。"

    if materials and materials != "（无可用素材）":
        return f"基于已有数据，以下是分析要点：\n{materials[:500]}\n\n---\n{ULTIMATE_FALLBACK}"

    return ULTIMATE_FALLBACK


def _build_metric_table(research_data: dict) -> str:
    rows = []
    for company, years in research_data.items():
        for year_str, data in years.items():
            metrics = data.get("metrics", {})
            if metrics:
                row = f"**{company} {year_str}**: "
                items = [f"{k}={v}" for k, v in metrics.items() if v is not None]
                row += " | ".join(items)
                rows.append(row)
    if rows:
        return "\n".join(rows)
    return "（暂无结构化指标数据）"


def _finalize_content(content: str) -> str:
    if not content or content.strip() == "":
        return ULTIMATE_FALLBACK

    if len(content) > 100 and "不构成投资建议" not in content and "投资建议" not in content:
        content += "\n\n---\n**免责声明**: 本回答基于公开数据整理，不构成投资建议。"

    return content
