from __future__ import annotations

import os
import sys

from dotenv import load_dotenv


def _login_main() -> int:
    """`python -m lark_docx_edit_mcp login` 入口：走飞书 OAuth 拿 user tokens。"""

    load_dotenv()
    app_id = os.environ.get("LARK_APP_ID")
    app_secret = os.environ.get("LARK_APP_SECRET")
    if not app_id or not app_secret:
        print(
            "[login] 缺少 LARK_APP_ID / LARK_APP_SECRET，请通过环境变量或 .env 提供",
            file=sys.stderr,
        )
        return 2
    domain = os.environ.get("LARK_DOMAIN", "https://open.feishu.cn")
    try:
        port = int(os.environ.get("LARK_LOGIN_PORT", "8765"))
    except ValueError:
        print("[login] LARK_LOGIN_PORT 必须是整数", file=sys.stderr)
        return 2

    from .oauth import run_login_flow

    try:
        path = run_login_flow(
            app_id=app_id,
            app_secret=app_secret,
            domain=domain,
            redirect_port=port,
        )
    except Exception as e:
        print(f"[login] 失败: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(f"[login] done -> {path}")
    return 0


def _server_main() -> int:
    from .server import main

    main()
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "login":
        return _login_main()
    if argv and argv[0] in ("--help", "-h", "help"):
        print(
            "usage:\n"
            "  python -m lark_docx_edit_mcp           # 启动 MCP server (stdio)\n"
            "  python -m lark_docx_edit_mcp login     # 走 OAuth 拿并缓存 user_access_token"
        )
        return 0
    return _server_main()


if __name__ == "__main__":
    raise SystemExit(main())
