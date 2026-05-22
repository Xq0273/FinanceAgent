import asyncio
import json
from backend.core.logger import get_logger
from typing import Optional

from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel, Field

from backend.core.llm_safety import safe_llm_call
from backend.core.settings import settings

logger = get_logger(__name__)

# ── 模板体系 ──
TEMPLATES = {
    "sections": [
        "核心摘要",
        "业务概况",
        "财务全景",
        "杜邦分析",
        "行业与竞争力",
        "风险提示",
        "结论与展望",
    ],
    "instruction": "生成综合投资价值分析报告，引用数据时标注来源。关键数字用 **加粗** 标注。",
}

# ── Prompts ──

OUTLINE_PROMPT = """你是一个金融研报大纲规划专家。根据用户需求和数据情况，生成报告大纲。

用户问题：{query}
可用分析数据：{analysis_summary}
可用检索数据摘要：{research_summary}
用户偏好：{preferences}

输出 JSON：
{{
  "title": "贵州茅台2024年盈利能力分析报告",
  "sections": ["核心摘要", "公司概况", "营收与利润分析", "利润率分析", "杜邦分析", "行业对标", "风险提示", "结论与展望"]
}}

规则：
- title 需包含公司名和年份
- "核心摘要"放在第一，但最后撰写（需要在所有章节写完后提炼）
- 如果数据缺口严重，减少章节数
- 仅输出 JSON"""

SECTION_PROMPT = """你是一位资深行业研究员。请根据以下材料，撰写研报的「{section_title}」章节。

要求：
1. 使用专业、客观、严谨的研究语言，不夸大不隐瞒。
2. 每个结论必须有数据支撑，引用数据时在句末标注来源索引，如 [来源:N]。
3. 数值保留适当精度，不使用模糊表述（如"大幅增长"，应写成"同比增长15.2%"）。
4. 禁止编造材料中没有的数据、观点和结论。
5. 如果数据不足以支撑某个判断，请明确说明"现有数据不足以得出该结论"。
6. 关键数字用 **加粗** 标注。

需要撰写的章节：{section_title}

可用数据和分析：
{all_materials}

已有其他章节内容（供参考，避免重复）：
{other_sections}"""

SUMMARY_PROMPT = """你是一位金融研报编辑。基于以下已完成的所有章节内容，撰写「核心摘要」部分。

要求：
1. 控制在 3-5 句话，提炼最核心的结论和数据
2. 包含公司名和年份
3. 关键数字用 **加粗** 标注

所有章节内容：
{all_sections}"""


class ReferenceManager:
    def __init__(self, contexts: list[dict]):
        self.sources = {i: c for i, c in enumerate(contexts)}
        self.used: set[int] = set()

    def cite(self, source_id: int) -> str:
        self.used.add(source_id)
        return f"[来源:{source_id}]"

    def generate_reference_list(self) -> str:
        if not self.used:
            return ""
        lines = ["", "## 参考文献"]
        for sid in sorted(self.used):
            src = self.sources.get(sid, {})
            source_name = src.get("source", "未知来源")
            page = src.get("page", "")
            page_str = f", P{page}" if page else ""
            sample = src.get("text", "")[:80]
            lines.append(f"[{sid}] {source_name}{page_str} — {sample}...")
        return "\n".join(lines)


async def writer_node(state: dict) -> dict:
    query = state.get("user_query", "")
    research_data = state.get("research_data", {})
    analysis_data = state.get("analysis_data", {})
    current_task = state.get("current_task", {})
    task_id = current_task.get("task_id", "")
    review_comment = state.get("review_comment", "")
    review_status = state.get("review_status", "")
    writer_attempt = state.get("writer_attempt", 0)
    existing_metadata = state.get("draft_metadata", {})
    is_rewrite = review_status == "rejected" and review_comment

    if not research_data and not analysis_data:
        logger.info("[Writer] 无数据，跳过撰写")
        result = {"report_draft": "（数据不足，无法生成报告）", "needs_human_review": False, "writer_skip_reason": "no_data"}
        if task_id:
            plan_copy = list(state.get("plan", []))
            for t in plan_copy:
                if t["task_id"] == task_id:
                    t.update({"status": "failed", "summary": "无数据"})
                    break
            result["plan"] = plan_copy
        return result

    logger.info(f"[Writer] 开始 | 重写:{is_rewrite} | 尝试:{writer_attempt}/3")

    # ══════════════════════════════════════════════
    # Phase 1：大纲规划
    # ══════════════════════════════════════════════
    if is_rewrite and existing_metadata.get("sections"):
        outline = existing_metadata
        logger.info(f"[Writer] 复用已有大纲: {outline.get('title','')}")
    else:
        outline = await _plan_outline(query, research_data, analysis_data, state.get("memory_context", ""))
        if not outline or not outline.get("sections"):
            outline = {"title": "财务分析报告", "sections": TEMPLATES["sections"]}

    sections = outline.get("sections", [])
    title = outline.get("title", "财务分析报告")
    logger.info(f"[Writer] 大纲 | {title} | {len(sections)} 章节")

    # ══════════════════════════════════════════════
    # Phase 2：分章节撰写
    # ══════════════════════════════════════════════
    ref_mgr = _build_reference_manager(research_data)

    materials = _build_materials_text(research_data, analysis_data)
    logger.info(f"[Writer] 材料准备完成 | 引用源数:{len(ref_mgr.sources)}")

    all_materials_text = _format_materials(materials, ref_mgr)

    # 摘要最后写，其余章节并发
    ordered = [s for s in sections if s != "核心摘要"]
    section_drafts: dict[str, str] = {}

    async def write_one(section: str, other_titles: list[str]) -> tuple[str, str]:
        other = "其他章节标题: " + ", ".join(other_titles) if other_titles else "（无其他章节）"
        extra = ""
        if is_rewrite and review_comment:
            extra = f"\n\n用户反馈（请据此修正）：{review_comment}"

        prompt = SECTION_PROMPT.format(
            section_title=section,
            all_materials=all_materials_text,
            other_sections=other,
        ) + extra

        try:
            resp = await safe_llm_call(
                messages=[
                    SystemMessage(content=prompt),
                    HumanMessage(content=f"请撰写「{section}」章节"),
                ],
                model_name=settings.writer_model_name,
                base_url=settings.writer_base_url,
                api_key=settings.writer_api_key,
                max_retries=1,
            )
            return section, resp.content.strip()
        except Exception as e:
            logger.warning(f"[Writer] 章节'{section}'生成异常: {e}")
            return section, f"（{section}章节数据不足，暂略）"

    # 并发写所有非摘要章节（传递章节标题列表避免共享 dict 竞争）
    tasks = [write_one(s, [x for x in ordered if x != s]) for s in ordered]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    for r in results:
        if isinstance(r, Exception):
            continue
        sec, content = r
        section_drafts[sec] = content

    # 生成摘要（在最后，基于所有已写内容）
    if "核心摘要" in sections:
        all_content = "\n\n".join(f"## {k}\n{v}" for k, v in section_drafts.items())
        summary = await _generate_summary(all_content, title)
        section_drafts["核心摘要"] = summary

    # 组装全文
    full_sections = []
    for s in sections:
        if s in section_drafts:
            full_sections.append(f"## {s}\n{section_drafts[s]}")

    full_draft = f"# {title}\n\n" + "\n\n".join(full_sections)

    # 添加参考文献
    ref_list = ref_mgr.generate_reference_list()
    if ref_list:
        full_draft += ref_list

    # ══════════════════════════════════════════════
    # 输出
    # ══════════════════════════════════════════════
    word_count = len(full_draft)
    metadata = {
        "title": title,
        "sections": sections,
        "references": sorted(ref_mgr.used),
        "word_count": word_count,
        "version": (existing_metadata.get("version", 0) + 1) if is_rewrite else 1,
    }

    logger.info(f"[Writer] 完成 | 字数:{word_count} | 章节:{len(sections)} | 引用:{len(ref_mgr.used)}")

    plan_copy = list(state.get("plan", []))
    if task_id:
        for t in plan_copy:
            if t["task_id"] == task_id:
                t.update({
                    "status": "done",
                    "summary": f"生成{len(sections)}节研报，{word_count}字",
                    "draft_metadata": metadata,
                })
                break

    result = {
        "report_draft": full_draft,
        "needs_human_review": True,
        "review_status": "pending",
        "draft_metadata": metadata,
        "plan": plan_copy,
    }
    return result


class OutlinePlan(BaseModel):
    title: str = Field(default="财务分析报告", description="报告标题")
    sections: list[str] = Field(default=[], description="章节列表")


# ══════════════════════════════════════════════
#  Phase 1：大纲规划
# ══════════════════════════════════════════════

async def _plan_outline(
    query: str, research_data: dict, analysis_data: dict,
    preferences: str,
) -> Optional[dict]:
    try:
        result = await safe_llm_call(
            messages=[
                SystemMessage(content=OUTLINE_PROMPT.format(
                    query=query,
                    analysis_summary=_summarize_analysis(analysis_data),
                    research_summary=_summarize_research(research_data),
                    preferences=preferences or "无",
                )),
                HumanMessage(content=f"生成大纲，可用章节={TEMPLATES['sections']}"),
            ],
            model_name=settings.router_model_name,
            base_url=settings.router_base_url,
            api_key=settings.router_api_key,
            output_schema=OutlinePlan,
            max_retries=2,
        )
        return result.model_dump()
    except Exception as e:
        logger.warning(f"[Writer] 大纲规划异常: {e}")
        return None


# ══════════════════════════════════════════════
#  Phase 2：引用管理器 + 材料
# ══════════════════════════════════════════════

def _build_reference_manager(research_data: dict) -> ReferenceManager:
    contexts = []
    for company, years in research_data.items():
        for year_str, data in years.items():
            for chunk in data.get("chunks", []):
                contexts.append({
                    "text": chunk.get("text", "")[:200],
                    "source": chunk.get("source", f"{company}_{year_str}"),
                    "page": chunk.get("page", ""),
                })
    return ReferenceManager(contexts)


def _build_materials_text(research_data: dict, analysis_data: dict) -> dict:
    return {
        "research": _summarize_research(research_data),
        "analysis": json.dumps(analysis_data, ensure_ascii=False, indent=2) if analysis_data else "（无分析数据）",
    }


def _format_materials(materials: dict, ref_mgr: ReferenceManager) -> str:
    parts = []
    parts.append("=== 检索数据 ===")
    for sid, src in ref_mgr.sources.items():
        parts.append(f"[{sid}] {src['source']}: {src['text']}")
    parts.append("\n=== 分析结果 ===")
    parts.append(materials.get("analysis", ""))
    return "\n".join(parts)


# ══════════════════════════════════════════════
#  摘要生成
# ══════════════════════════════════════════════

async def _generate_summary(all_sections: str, title: str) -> str:
    try:
        resp = await safe_llm_call(
            messages=[
                SystemMessage(content=SUMMARY_PROMPT.format(all_sections=all_sections)),
                HumanMessage(content=f"为《{title}》撰写核心摘要"),
            ],
            model_name=settings.writer_model_name,
            base_url=settings.writer_base_url,
            api_key=settings.writer_api_key,
            max_retries=2,
        )
        return resp.content.strip()
    except Exception as e:
        logger.warning(f"[Writer] 摘要生成异常: {e}")
        return "（摘要生成失败）"


# ══════════════════════════════════════════════
#  辅助函数
# ══════════════════════════════════════════════

def _summarize_research(research_data: dict) -> str:
    lines = []
    for company, years in research_data.items():
        for year_str, data in years.items():
            chunks = data.get("chunks", [])
            sources = data.get("sources", [])
            sample = chunks[0]["text"][:200] if chunks else "无具体文本"
            lines.append(f"【{company} {year_str}】来源:{', '.join(sources[:2])} | 摘要:{sample}")
    return "\n\n".join(lines) if lines else "（无检索数据）"


def _summarize_analysis(analysis_data: dict) -> str:
    if not analysis_data:
        return "（无分析数据）"
    lines = []
    for company, years in analysis_data.items():
        for year_str, data in years.items():
            interp = data.get("analysis_text", "") if isinstance(data, dict) else ""
            lines.append(f"【{company} {year_str}】{interp[:200]}")
    return "\n\n".join(lines) if lines else json.dumps(analysis_data, ensure_ascii=False, indent=2)[:1000]



