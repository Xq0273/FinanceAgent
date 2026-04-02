import json
import os
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field


class McpOAuthConfig(BaseModel):
    enabled: bool = True
    token_url: str = Field(description="获取OAuth token 的API 端点地址")
    grant_type: Literal["client_credentials", "refresh_token"] = "client_credentials"
    client_id: str | None = None
    client_secret: str | None = None
    refresh_token: str | None = None
    scope: str | None = None
    audience: str | None = None

    token_field: str = "access_token"
    token_type_field: str = "token_type"
    expires_in_field: str = "expires_in"
    default_token_type: str = "Bearer"

    refresh_skew_seconds: int = 60
    extra_token_params: dict[str, str] = Field(default_factory=dict)


class McpServerConfig(BaseModel):
    enabled: bool = True
    type: str = "stdio"
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)

    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    oauth: McpOAuthConfig | None = None  # 动态鉴权配置
    description: str = ""


class ExtensionsConfig(BaseModel):
    mcp_servers: dict[str, McpServerConfig] = Field(default_factory=dict, alias="mcpServers")

    @classmethod
    def from_file(cls, config_path: str | None = None) -> "ExtensionsConfig":
        path = Path(config_path) if config_path else Path.cwd() / "extensions_config.json"
        if not path.exists():
            path = Path.cwd().parent / "extensions_config.json"
        if not path.exists():
            return cls(mcp_servers={})
        with open(path, encoding="utf-8") as f:
            config_data = json.load(f)
        cls._resolve_env_variables(config_data)
        return cls.model_validate(config_data)

    @classmethod
    def _resolve_env_variables(cls, config: dict) -> None:
        """
        递归遍历配置字典。
        如果在配置文件里写了 "$GITHUB_TOKEN"，会自动把它替换成系统环境变量中的真实值。
        """
        for key, value in config.items():
            if isinstance(value, str):
                config[key] = os.path.expandvars(value)
            elif isinstance(value, dict):
                cls._resolve_env_variables(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        cls._resolve_env_variables(item)

    def get_enabled_servers(self) -> dict[str, McpServerConfig]:
        """过滤掉被禁用的服务器，只返回 enabled=True 的节点"""
        return {name: cfg for name, cfg in self.mcp_servers.items() if cfg.enabled}