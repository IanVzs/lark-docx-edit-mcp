"""飞书 / Lark 开放平台 HTTP client。

鉴权优先级：
1. `user_access_token`（静态字符串，由 env `LARK_USER_ACCESS_TOKEN` 提供，不会自动 refresh）
2. `oauth_store`（`oauth.TokenStore`）—— 快过期时自动 refresh
3. tenant_access_token（应用身份，7200s TTL）

域名通过 `LARK_DOMAIN` 切换：
- 国内 https://open.feishu.cn （默认）
- 海外 https://open.larksuite.com
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any, Optional

import httpx


if TYPE_CHECKING:  # 避免运行时循环导入
    from .oauth import TokenStore


class LarkAPIError(RuntimeError):
    """飞书开放平台业务错误（code != 0）。"""

    def __init__(
        self,
        code: int,
        msg: str,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ):
        self.code = code
        self.msg = msg
        self.method = method
        self.path = path
        self.payload = payload or {}
        super().__init__(f"Lark API {method} {path} failed: code={code} msg={msg}")


class LarkClient:
    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        domain: str = "https://open.feishu.cn",
        user_access_token: Optional[str] = None,
        oauth_store: Optional["TokenStore"] = None,
        timeout: float = 30.0,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.domain = domain.rstrip("/")
        self.user_access_token = user_access_token
        self.oauth_store = oauth_store
        self._tenant_token: Optional[str] = None
        self._tenant_token_expires_at: float = 0.0
        self._token_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(timeout=timeout)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _refresh_tenant_token(self) -> str:
        """获取 / 刷新 tenant_access_token，提前 5 分钟到期就刷新。"""

        async with self._token_lock:
            now = time.time()
            if self._tenant_token and now < self._tenant_token_expires_at - 300:
                return self._tenant_token
            r = await self._client.post(
                f"{self.domain}/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": self.app_id, "app_secret": self.app_secret},
            )
            r.raise_for_status()
            data = r.json()
            if data.get("code") != 0:
                raise LarkAPIError(
                    code=int(data.get("code", -1)),
                    msg=str(data.get("msg", "")),
                    method="POST",
                    path="/open-apis/auth/v3/tenant_access_token/internal",
                    payload=data,
                )
            self._tenant_token = data["tenant_access_token"]
            self._tenant_token_expires_at = now + int(data.get("expire", 7200))
            return self._tenant_token

    async def _ensure_oauth_fresh(self) -> None:
        """若 oauth_store 的 access token 快过期，用 tenant token 触发 refresh。"""

        store = self.oauth_store
        if store is None:
            return
        # 双检查：先无锁快判，再锁内确认
        if not store.access_expiring_soon():
            return
        async with self._token_lock:
            if not store.access_expiring_soon():
                return
            # refresh 需要 tenant token（不通过 _token_lock 递归，直接内联刷新逻辑）
            now = time.time()
            if not self._tenant_token or now >= self._tenant_token_expires_at - 300:
                r = await self._client.post(
                    f"{self.domain}/open-apis/auth/v3/tenant_access_token/internal",
                    json={"app_id": self.app_id, "app_secret": self.app_secret},
                )
                r.raise_for_status()
                d = r.json()
                if d.get("code") != 0:
                    raise LarkAPIError(
                        code=int(d.get("code", -1)),
                        msg=str(d.get("msg", "")),
                        method="POST",
                        path="/open-apis/auth/v3/tenant_access_token/internal",
                        payload=d,
                    )
                self._tenant_token = d["tenant_access_token"]
                self._tenant_token_expires_at = now + int(d.get("expire", 7200))
            await store.refresh(self._client, self._tenant_token)

    async def _auth_header(self) -> dict[str, str]:
        if self.user_access_token:
            return {"Authorization": f"Bearer {self.user_access_token}"}
        if self.oauth_store is not None:
            await self._ensure_oauth_fresh()
            token = self.oauth_store.access_token
            if not token:
                raise RuntimeError(
                    "oauth_store 未存有 access_token，请先跑 "
                    "`python -m lark_docx_edit_mcp login`"
                )
            return {"Authorization": f"Bearer {token}"}
        token = await self._refresh_tenant_token()
        return {"Authorization": f"Bearer {token}"}

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.domain}{path}"
        headers = await self._auth_header()
        headers["Content-Type"] = "application/json; charset=utf-8"
        r = await self._client.request(
            method.upper(),
            url,
            params=params,
            json=json,
            headers=headers,
        )
        try:
            data = r.json()
        except Exception:
            r.raise_for_status()
            raise
        if isinstance(data, dict) and data.get("code") not in (0, None):
            raise LarkAPIError(
                code=int(data.get("code", -1)),
                msg=str(data.get("msg", "")),
                method=method.upper(),
                path=path,
                payload=data,
            )
        return data
