import json
from backend.core.logger import get_logger
from langchain_core.tools import tool

logger = get_logger(__name__)


@tool
async def web_search_tool(query: str, max_results: int = 5) -> str:
    """互联网搜索（MCP Tavily）。获取最新的公开信息，用于补充财报数据之外的上下文。"""
    from backend.core.mcp import get_mcp_tool

    tavily = get_mcp_tool("tavily-search__tavily_search")
    if not tavily:
        raise RuntimeError("MCP Tavily 搜索服务不可用")

    try:
        result = await tavily.ainvoke({"query": query, "max_results": max_results})
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"[WebSearch] Tavily 搜索异常: {e}")
        raise RuntimeError(f"搜索服务暂不可用: {type(e).__name__}") from e
