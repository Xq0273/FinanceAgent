import asyncio
from backend.core.logger import get_logger
import os
from pathlib import Path
from typing import Any, Tuple
from .config import ExtensionsConfig
from .auth import OAuthTokenManager, build_oauth_interceptor
from dotenv import load_dotenv

logger = get_logger(__name__)
load_dotenv()


def build_servers_config(config: ExtensionsConfig) -> dict[str, dict[str, Any]]:
    servers_config = {}
    for name, cfg in config.get_enabled_servers().items():
        transport = cfg.type or "stdio"
        params = {"transport": transport}
        if transport == "stdio":
            params.update({"command": cfg.command, "args": cfg.args, "env": cfg.env})

        elif transport in ("sse", "http"):
            params.update({"url": cfg.url, "headers": cfg.headers})

        servers_config[name] = params

    return servers_config


_mcp_cache_state = {
    "client": None,      # 保存存活的客户端实例
    "tools": [],         # 缓存解析好的 LangChain BaseTool 列表
    "initialized": False # 标记是否已经初始化
}
_initialization_lock = asyncio.Lock()  # 防止多请求同时触发初始化拉起多个相同的子进程
_config_mtime: float | None = None     # 记录配置文件的最后修改时间


def _get_config_mtime() -> float | None:
    """获取配置文件的物理修改时间戳，用于判断是否需要热重载"""
    path = Path.cwd() / "extensions_config.json"
    if not path.exists():
        path = Path.cwd().parent / "extensions_config.json"
    return os.path.getmtime(path) if path.exists() else None


async def _inner_load_mcp_tools() -> Tuple[Any, list[Any]]:
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError:
        logger.warning("未检测到 langchain_mcp_adapters，跳过 MCP 节点加载。")
        return None, []

    config = ExtensionsConfig.from_file()
    servers_config = build_servers_config(config)

    if not servers_config:
        return None, []

    # 初始化鉴权
    token_manager = OAuthTokenManager.from_config(config)
    interceptors = [build_oauth_interceptor(token_manager)] if token_manager._oauth_by_server else []

    try:
        logger.info(f"初始化MCP客户端，正在连接{len(servers_config)}个外部服务器")
        client = MultiServerMCPClient(
            servers_config,
            tool_interceptors=interceptors,
            tool_name_prefix=True
        )
        tools = await client.get_tools()
        logger.info(f"成功加载{len(tools)}个MCP工具！")
        return client, tools
    except Exception as e:
        logger.error(f"加载 MCP 工具失败: {e}", exc_info=True)

        return None, []


async def aget_cached_mcp_tools() -> list[Any]:
    global _mcp_cache_state, _config_mtime
    current_mtime = _get_config_mtime()

    is_stale = _mcp_cache_state["initialized"] and _config_mtime and current_mtime and current_mtime > _config_mtime

    if _mcp_cache_state["initialized"] and not is_stale:
        return _mcp_cache_state["tools"]

    async with _initialization_lock:
        current_mtime = _get_config_mtime()
        is_stale = _mcp_cache_state["initialized"] and _config_mtime and current_mtime and current_mtime > _config_mtime

        if is_stale:
            logger.info("监测到 MCP 配置变更，正在执行热重载...")
            _mcp_cache_state["client"] = None
            _mcp_cache_state["initialized"] = False

        if _mcp_cache_state["initialized"]:
            return _mcp_cache_state["tools"]

        client, tools = await _inner_load_mcp_tools()
        _mcp_cache_state["client"] = client
        _mcp_cache_state["tools"] = tools
        _mcp_cache_state["initialized"] = True
        _config_mtime = _get_config_mtime()

        return tools


async def close_mcp_client():
    """FastAPI 停止时调用，清理状态引用的钩子"""
    global _mcp_cache_state
    if _mcp_cache_state["client"]:
        logger.info("🧹 正在清理 MCP 客户端引用上下文...")
        _mcp_cache_state["client"] = None
        _mcp_cache_state["initialized"] = False
        logger.info("✅ MCP 状态清理完毕。")