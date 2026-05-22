from backend.core.logger import get_logger
from typing import Optional

from langchain_core.tools import tool

from backend.rag.retriever.retriever import get_retriever
from backend.rag.reranker.reranker import get_reranker
from backend.core.settings import settings

logger = get_logger(__name__)


@tool
async def search_reports_tool(
    query: str,
    company: Optional[str] = None,
    year: Optional[int] = None,
    top_k: int = 5,
) -> list[dict]:
    """检索财报文档。支持按公司名和年份过滤，返回排序后的文本片段及来源。"""
    try:
        retriever = await get_retriever()
        reranker = await get_reranker()

        filter_dict = {}
        if company:
            filter_dict["company"] = company
        if year:
            filter_dict["year"] = str(year)
        if settings.keyword_filter_enabled and filter_dict:
            nodes = await retriever.retrieve(query=query, filter_dict=filter_dict)
        else:
            nodes = await retriever.retrieve(query=query)

        if not nodes:
            raise ValueError("检索结果为空")

        reranked = await reranker.rerank(query=query, initial_nodes=nodes)
        reranked = reranked[:top_k]

        return [
            {"text": n.node.text[:500], "source": n.node.metadata.get("file_name", "未知来源"), "page": n.node.metadata.get("page_numbers", "")}
            for n in reranked
        ]

    except Exception as e:
        logger.warning(f"检索工具异常: {e}")
        return []
