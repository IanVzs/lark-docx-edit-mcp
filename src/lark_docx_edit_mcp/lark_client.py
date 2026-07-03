"""飞书 / Lark 开放平台 HTTP client。

支持 tenant_access_token（应用身份）和 user_access_token（用户身份）两种鉴权。
默认走 tenant，环境变量提供 user token 时优先用 user token。

域名通过 LARK_DOMAIN 切换：
- 国内：https://open.feishu.cn  (默认)
- 海外：https://open.larksuite.com
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

import httpx


class LarkAPIError(RuntimeError):
    """飞书开放平台业务错误（code != 0）。"""

    def __init__(self, code: int, msg: str, method: str, path: str, payload: dict | None = None):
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
        timeout: float = 30.0,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.domain = domain.rstrip("/")
        self.user_access_token = user_access_token
        self._tenant_token: Optional[str] = None
        # 飞书 tenant_access_token 默认 7200s 有效，提前 5min 刷新
        self._tenant_token_expires_at: float = 0.0
        self._token_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(timeout=timeout)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _refresh_tenant_token(self) -> str:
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

    async def _auth_header(self) -> dict[str, str]:
        if self.user_access_token:
            return {"Authorization": f"Bearer {self.user_access_token}"}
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
