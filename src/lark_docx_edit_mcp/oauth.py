"""飞书 / Lark OAuth 2.0 授权流程与 user_access_token 缓存 / 刷新。

设计目标：让终端用户跑一次 `python -m lark_docx_edit_mcp login`，之后 MCP server
自动使用用户身份访问飞书 API，不再需要把应用逐一加到每个文档的协作者里。

Token 存储：默认 ~/.lark_docx_edit_mcp/tokens.json（可用 LARK_TOKEN_CACHE_DIR 覆盖）。
访问权限设为 0600，仅本用户可读写。
"""

from __future__ import annotations

import http.server
import json
import os
import secrets
import socketserver
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Optional

import httpx


def default_cache_dir() -> Path:
    override = os.environ.get("LARK_TOKEN_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    return Path("~/.lark_docx_edit_mcp").expanduser()


class TokenStore:
    """封装 tokens.json 的读写、有效期判断与 refresh 调用。"""

    def __init__(self, app_id: str, domain: str, cache_dir: Optional[Path] = None) -> None:
        self.app_id = app_id
        self.domain = domain.rstrip("/")
        self.cache_dir = cache_dir or default_cache_dir()
        self.path = self.cache_dir / "tokens.json"
        self.data: dict[str, Any] = {}

    def load(self) -> bool:
        """从磁盘读入。若 app_id 不匹配或文件不存在，返回 False。"""

        if not self.path.exists():
            return False
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        if data.get("app_id") != self.app_id:
            return False
        self.data = data
        return True

    def save(self, data: dict[str, Any]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        merged = {**data, "app_id": self.app_id, "domain": self.domain}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        tmp.replace(self.path)
        self.data = merged

    @property
    def access_token(self) -> Optional[str]:
        return self.data.get("access_token")

    @property
    def refresh_token(self) -> Optional[str]:
        return self.data.get("refresh_token")

    def access_expiring_soon(self, buffer_sec: int = 300) -> bool:
        exp = float(self.data.get("access_expires_at") or 0)
        return time.time() >= exp - buffer_sec

    def refresh_expired(self) -> bool:
        exp = float(self.data.get("refresh_expires_at") or 0)
        return time.time() >= exp

    async def refresh(self, http_client: httpx.AsyncClient, app_access_token: str) -> None:
        """用 refresh_token 换新 access_token（会一并更新 refresh_token）。"""

        if not self.refresh_token:
            raise RuntimeError(
                "TokenStore 里没有 refresh_token，请重新跑 "
                "`python -m lark_docx_edit_mcp login`"
            )
        if self.refresh_expired():
            raise RuntimeError(
                "refresh_token 已过期（默认 30 天），请重新跑 "
                "`python -m lark_docx_edit_mcp login`"
            )
        r = await http_client.post(
            f"{self.domain}/open-apis/authen/v1/oidc/refresh_access_token",
            json={"grant_type": "refresh_token", "refresh_token": self.refresh_token},
            headers={
                "Authorization": f"Bearer {app_access_token}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        r.raise_for_status()
        payload = r.json()
        if payload.get("code") != 0:
            raise RuntimeError(f"refresh_access_token failed: {payload}")
        d = payload.get("data") or {}
        now = time.time()
        self.save(
            {
                **self.data,
                "access_token": d["access_token"],
                "refresh_token": d.get("refresh_token", self.refresh_token),
                "access_expires_at": now + int(d.get("expires_in", 7200)),
                "refresh_expires_at": now
                + int(d.get("refresh_expires_in", 30 * 24 * 3600)),
                "scope": d.get("scope", self.data.get("scope", "")),
            }
        )


def run_login_flow(
    app_id: str,
    app_secret: str,
    *,
    domain: str = "https://open.feishu.cn",
    redirect_port: int = 8765,
    redirect_host: str = "127.0.0.1",
    cache_dir: Optional[Path] = None,
    timeout_sec: int = 300,
) -> Path:
    """走一次飞书 Authorization Code 授权流程，把 tokens 落盘。返回存储路径。

    要求：
    - 飞书开发者后台已经把 `http://<redirect_host>:<redirect_port>/callback` 加到
      应用的重定向 URL 白名单。
    - 应用已开启需要的 scope（比如 docx:document）；用户授权时会拿到应用配置的全部 scope。
    """

    domain = domain.rstrip("/")
    redirect_uri = f"http://{redirect_host}:{redirect_port}/callback"
    state = secrets.token_urlsafe(16)

    query = {
        "app_id": app_id,
        "redirect_uri": redirect_uri,
        "state": state,
    }
    auth_url = f"{domain}/open-apis/authen/v1/authorize?" + urllib.parse.urlencode(query)

    got: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            got_state = (qs.get("state") or [""])[0]
            if got_state != state:
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<h1>State mismatch</h1>")
                return
            if not code:
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<h1>No code in query</h1>")
                return
            got["code"] = code
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                "<h1>Login OK</h1><p>You can close this window now.</p>".encode("utf-8")
            )

        def log_message(self, *args: Any, **kwargs: Any) -> None:  # 静音
            return

    with socketserver.TCPServer((redirect_host, redirect_port), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print(f"[login] 打开浏览器授权: {auth_url}", file=sys.stderr)
            print(
                f"[login] 请确认飞书应用后台已把 {redirect_uri} 加到重定向 URL 白名单",
                file=sys.stderr,
            )
            webbrowser.open(auth_url)
            start = time.time()
            while "code" not in got and time.time() - start < timeout_sec:
                time.sleep(0.3)
        finally:
            server.shutdown()

    if "code" not in got:
        raise TimeoutError(f"等待授权超时（{timeout_sec}s 未收到 callback）")

    code = got["code"]
    print(f"[login] 收到 authorization code (len={len(code)})，换 access_token …", file=sys.stderr)

    with httpx.Client(timeout=30.0) as http_client:
        r = http_client.post(
            f"{domain}/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": app_id, "app_secret": app_secret},
        )
        r.raise_for_status()
        d = r.json()
        if d.get("code") != 0:
            raise RuntimeError(f"获取 tenant_access_token 失败: {d}")
        tenant_token = d["tenant_access_token"]

        r = http_client.post(
            f"{domain}/open-apis/authen/v1/oidc/access_token",
            json={"grant_type": "authorization_code", "code": code},
            headers={
                "Authorization": f"Bearer {tenant_token}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        r.raise_for_status()
        d = r.json()
        if d.get("code") != 0:
            raise RuntimeError(f"换 access_token 失败: {d}")
        token_data = d.get("data") or {}

    store = TokenStore(app_id=app_id, domain=domain, cache_dir=cache_dir)
    now = time.time()
    store.save(
        {
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token", ""),
            "access_expires_at": now + int(token_data.get("expires_in", 7200)),
            "refresh_expires_at": now
            + int(token_data.get("refresh_expires_in", 30 * 24 * 3600)),
            "scope": token_data.get("scope", ""),
        }
    )
    print(f"[login] tokens 已保存到 {store.path}", file=sys.stderr)
    return store.path
