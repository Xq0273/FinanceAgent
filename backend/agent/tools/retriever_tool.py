import asyncio
import logging
from typing import Optional
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from backend.rag import get_retriever
from backend.rag import get_reranker

logger = logging.getLogger(__name__)

MAX_CONCURRENT_SEARCHES = 8
search_semaphore = asyncio.Semaphore(MAX_CONCURRENT_SEARCHES)


class FinancialSearchInput(BaseModel):
    query: str = Field(description="核心检索词或完整问题。")
    company: Optional[str] = Field(default=None, description="【指令中未明确提到就留空，别猜测】公司名称，必须全称或标准简称。")
    year: Optional[str] = Field(default=None, description="【指令中未明确提到就留空，别猜测】财报年份。")


@tool("search_financial_reports", args_schema=FinancialSearchInput)
async def search_financial_reports(query: str, company: Optional[str] = None, year: Optional[str] = None) -> str:
    """
        核心财务事实库检索工具。
        当你需要查询特定公司在某一年份的财务指标（如营收、净利润、毛利率等）或具体财报内容时，必须调用此工具。

        参数说明:
        - query: 具体的检索问题或要提取的核心指标名称，例如 "2025年净利润及同比增长率"。
        - company: 目标公司的全称或简称，例如 "比亚迪" 或 "特斯拉"。
        - year: 财报的所属年份或财报周期，例如 "2025" 或 "2025Q3"。
        【警告】：
    1. 你必须严格根据【任务指令】提取参数！
    2. 绝不允许盲目照抄上述参数示例！如果指令只是要求“企业简介”，绝不允许自行去查具体的营收和利润！
        """
    async with search_semaphore:
        logger.info(f"[Tool Call] 触发检索 | 关键词: {query} | 公司: {company} | 年份: {year}")

        retriever = await get_retriever()
        reranker = await get_reranker()
        filter_dict = {}

        if company and str(company).strip() and str(company).strip() not in ["无", "null", "None"]:
            filter_dict["company"] = str(company).strip()

        if year and str(year).strip() and str(year).strip() not in ["无", "null", "None"]:
            filter_dict["year"] = str(year).strip()

        if filter_dict:
            logger.info(f"应用严格过滤条件: {filter_dict}")
        else:
            logger.info(f"触发全局宽泛检索 (无公司/年份限制)")

        try:

            raw_chunks = await retriever.retrieve(
                query,
                filter_dict if filter_dict else None
            )
            if not raw_chunks:
                return f"未检索到与 '{query}' 相关的财报数据。请尝试更换更通用的关键词。"

            seen_ids = set()
            unique_chunks = []
            for chunk in raw_chunks:
                chunk_id = chunk.node.node_id if hasattr(chunk, 'node') else None
                if chunk_id and chunk_id not in seen_ids:
                    seen_ids.add(chunk_id)
                    unique_chunks.append(chunk)

            if not unique_chunks:
                return "【检索终止通告】底层企业数据库中确实没有关于该关键词或该公司的任何资料。请立刻停止检索，直接回复用户暂无该数据。"

            reranked_results = await reranker.rerank(
                query=query,
                initial_nodes=unique_chunks
            )
            context_parts = []
            for i, chunk in enumerate(reranked_results):
                metadata = chunk.node.metadata
                content = chunk.node.text.strip()

                hierarchy = metadata.get("hierarchy", "未知章节")
                page = metadata.get("page_numbers", "未知")
                file_name = metadata.get("file_name", "未知文档")
                chunk_type = metadata.get("type", "text")
                format_hint = "【注意：此为表格数据】 " if chunk_type == "table" else ""

                part = (
                    f"--- [资料片段 {i + 1}] ---\n"
                    f"来源: 【{file_name}】 | 层级: {hierarchy} | 页码: {page}\n"
                    f"{format_hint}正文内容: \n{content}\n"
                )
                context_parts.append(part)

            final_context = "\n\n".join(context_parts)
            logger.info(f"异步工具执行完毕 | 最终返回上下文长度: {len(final_context)}")
            return final_context

        except Exception as e:
            logger.error(f"检索工具执行异常: {str(e)}", exc_info=True)
            return f"工具调用失败，系统底层出错: {str(e)}"
