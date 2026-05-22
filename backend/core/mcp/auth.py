import asyncio
import httpx
from dataclasses import dataclass
from datetime import timezone, datetime, timedelta
from typing import Any

from .config import ExtensionsConfig, McpOAuthConfig


@dataclass
class OAuthToken:
    """定义在内存中缓存的令牌数据结构"""
    access_token: str
    token_type: str
    expires_at: datetime


class OAuthTokenManager:

    def __init__(self, oauth_by_server: dict[str, McpOAuthConfig]):
        self._oauth_by_server = oauth_by_server
        self._tokens: dict[str, OAuthToken] = {}
        self._locks: dict[str, asyncio.Lock] = {name: asyncio.Lock() for name in oauth_by_server}

    @classmethod
    def from_config(cls, config: ExtensionsConfig) -> "OAuthTokenManager":
        oauth_by_server = {
            name: cfg.oauth for name, cfg in config.get_enabled_servers().items()
        }
        return cls(oauth_by_server)

    async def get_authorization_header(self, server_name: str) -> str | None:
        """获取拼接好的 Auth Header 字符串"""
        oauth = self._oauth_by_server.get(server_name)
        if not oauth:
            return None
        lock = self._locks[server_name]
        async with lock:
            token = self._tokens.get(server_name)
            if token and not self._is_expiring(token, oauth):
                return f"{token.token_type} {token.access_token}"

            fresh = await self._fetch_token(oauth)
            self._tokens[server_name] = fresh
            return f"{fresh.token_type} {fresh.access_token}"

    @staticmethod
    def _is_expiring(token: OAuthToken, oauth: McpOAuthConfig) -> bool:
        """判断是否需要提前刷新Token"""
        now = datetime.now(timezone.utc)
        return token.expires_at <= now + timedelta(seconds=oauth.refresh_skew_seconds)

    async def _fetch_token(self, oauth: McpOAuthConfig) -> OAuthToken:
        data = {"grant_type": oauth.grant_type, **oauth.extra_token_params}
        # 根据不同的授权模式组装请求体
        if oauth.grant_type == "client_credentials":
            data["client_id"] = oauth.client_id or ""
            data["client_secret"] = oauth.client_secret or ""
        elif oauth.grant_type == "refresh_token":
            data["refresh_token"] = oauth.refresh_token or ""
            if oauth.client_id: data["client_id"] = oauth.client_id
            if oauth.client_secret: data["client_secret"] = oauth.client_secret

        if oauth.scope:
            data["scope"] = oauth.scope

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(oauth.token_url, data=data)
            response.raise_for_status()
            payload = response.json()

        return OAuthToken(
            access_token=payload.get(oauth.token_field, ""),
            token_type=str(payload.get(oauth.token_type_field, oauth.default_token_type)),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=max(int(payload.get(oauth.expires_in_field, 3600)), 1))

        )


def build_oauth_interceptor(token_manager: OAuthTokenManager):
    async def oauth_interceptor(request: Any, handler: Any) -> Any:
        header = await token_manager.get_authorization_header(request.server_name)
        if not header:
            return await handler(request)

        updated_headers = dict(request.headers or {})
        updated_headers["Authorization"] = header
        return await handler(request.override(headers=updated_headers))

    return oauth_interceptor
