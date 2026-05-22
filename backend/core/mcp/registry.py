from backend.core.logger import get_logger

logger = get_logger(__name__)

_mcp_tools: dict[str, object] = {}


def register_mcp_tools(tools: list):
    global _mcp_tools
    _mcp_tools = {t.name: t for t in tools}
    logger.info(f"MCP 工具注册完毕 | 数量: {len(tools)} | 列表: {list(_mcp_tools.keys())}")


def get_mcp_tool(name: str):
    return _mcp_tools.get(name)


def get_all_mcp_tools() -> dict[str, object]:
    return dict(_mcp_tools)
