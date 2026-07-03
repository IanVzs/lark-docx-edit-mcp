"""lark-docx-edit-mcp: 通过 MCP 编辑飞书 / Lark 在线 docx 文档（块级 CRUD）。"""

from .lark_client import LarkAPIError, LarkClient

__version__ = "0.2.0"

__all__ = ["LarkClient", "LarkAPIError", "__version__"]
