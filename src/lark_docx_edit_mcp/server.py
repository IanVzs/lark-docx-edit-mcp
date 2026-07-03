"""lark-docx-edit-mcp 主入口（FastMCP）。

提供「列块 / 取块 / 改文本 / 追加文本块 / 查找替换 / 删除区间」7 个工具，
通过飞书 / Lark 开放平台 docx v1 block API 操作在线文档。

环境变量：
- LARK_APP_ID                必填，飞书自建应用 App ID
- LARK_APP_SECRET            必填，飞书自建应用 App Secret
- LARK_DOMAIN                可选，默认 https://open.feishu.cn；海外为 https://open.larksuite.com
- LARK_USER_ACCESS_TOKEN     可选，配置后优先用用户身份；否则用 tenant_access_token
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from .block_helpers import (
    BLOCK_TYPE_TO_FIELD,
    STYLE_TO_BLOCK_TYPE,
    build_text_block,
    extract_text,
)
from .lark_client import LarkAPIError, LarkClient


load_dotenv()


_client: Optional[LarkClient] = None
_client_lock = asyncio.Lock()


async def _get_client() -> LarkClient:
    global _client
    if _client is not None:
        return _client
    async with _client_lock:
        if _client is not None:
            return _client
        app_id = os.environ.get("LARK_APP_ID")
        app_secret = os.environ.get("LARK_APP_SECRET")
        if not app_id or not app_secret:
            raise RuntimeError(
                "缺少 LARK_APP_ID / LARK_APP_SECRET 环境变量，请在 mcp.json 的 env 里配置"
            )
        _client = LarkClient(
            app_id=app_id,
            app_secret=app_secret,
            domain=os.environ.get("LARK_DOMAIN", "https://open.feishu.cn"),
            user_access_token=(os.environ.get("LARK_USER_ACCESS_TOKEN") or None),
        )
        return _client


mcp = FastMCP("lark-docx-edit")


def _wrap_error(e: Exception) -> dict[str, Any]:
    if isinstance(e, LarkAPIError):
        return {
            "ok": False,
            "error": "LarkAPIError",
            "code": e.code,
            "msg": e.msg,
            "method": e.method,
            "path": e.path,
            "payload": e.payload,
        }
    return {"ok": False, "error": type(e).__name__, "msg": str(e)}


@mcp.tool()
async def docx_list_blocks(
    document_id: str,
    max_items: int = 300,
) -> dict[str, Any]:
    """列出指定飞书 docx 文档下的所有块（block_id + 父块 + 类型 + 文本预览）。

    document_id 即文档 URL 中 /docx/<id> 的 <id> 部分。
    max_items 控制返回的最大条数（避免大文档刷屏），默认 300。
    每条返回字段：block_id / parent_id / block_type / preview（前 120 字符纯文本）。
    """

    try:
        client = await _get_client()
        items: list[dict[str, Any]] = []
        page_token: Optional[str] = None
        while True:
            params: dict[str, Any] = {"page_size": 500}
            if page_token:
                params["page_token"] = page_token
            data = await client.request(
                "GET",
                f"/open-apis/docx/v1/documents/{document_id}/blocks",
                params=params,
            )
            for block in data.get("data", {}).get("items", []) or []:
                items.append(
                    {
                        "block_id": block.get("block_id"),
                        "parent_id": block.get("parent_id"),
                        "block_type": block.get("block_type"),
                        "preview": extract_text(block)[:120],
                    }
                )
                if len(items) >= max_items:
                    break
            if len(items) >= max_items:
                break
            page_token = data.get("data", {}).get("page_token")
            if not page_token:
                break
        return {"ok": True, "count": len(items), "items": items}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_get_block(document_id: str, block_id: str) -> dict[str, Any]:
    """获取单个块的原始 JSON（含 elements / style 等完整结构）。"""

    try:
        client = await _get_client()
        data = await client.request(
            "GET",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
        )
        block = data.get("data", {}).get("block") or data.get("data") or data
        return {"ok": True, "block": block, "text_preview": extract_text(block)}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_update_text(
    document_id: str,
    block_id: str,
    new_text: str,
) -> dict[str, Any]:
    """把某个块的文本整体替换成 new_text（纯文本，丢弃原有内联样式与超链接）。

    适用于普通段落 / 标题 / 列表项 / 引用 / 待办的文本部分修改。
    会真的写入飞书在线文档，请先用 docx_list_blocks 或 docx_get_block 确认 block_id。
    """

    try:
        client = await _get_client()
        body = {
            "update_text_elements": {
                "elements": [{"text_run": {"content": new_text}}]
            }
        }
        data = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            json=body,
        )
        block = data.get("data", {}).get("block") or data
        return {"ok": True, "block": block}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_append_text_blocks(
    document_id: str,
    parent_block_id: str,
    texts: list[str],
    style: str = "text",
    index: int = -1,
) -> dict[str, Any]:
    """在父块下追加一批文本块（段落 / 标题 / 列表项 / 引用 / 待办）。

    - parent_block_id: 父块 ID；要追加在文档根（页面）的末尾，传入 document_id 即可。
    - texts: 每个字符串生成一个块，单次最多 50 个。
    - style: text/p/h1..h9/bullet/ordered/quote/todo（默认 text）。
    - index: 插入位置，-1=末尾，0=最前面，其他为子块数组下标。
    """

    try:
        if not texts:
            raise ValueError("texts 不能为空")
        if len(texts) > 50:
            raise ValueError("飞书单次创建子块上限 50 个，请分批调用")
        if style.lower() not in STYLE_TO_BLOCK_TYPE:
            raise ValueError(
                f"style {style!r} 不支持; 可选: {sorted(STYLE_TO_BLOCK_TYPE)}"
            )
        children = [build_text_block(t, style=style) for t in texts]
        client = await _get_client()
        data = await client.request(
            "POST",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_block_id}/children",
            json={"index": index, "children": children},
        )
        return {"ok": True, "data": data.get("data") or data}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_replace_text_in_block(
    document_id: str,
    block_id: str,
    find: str,
    replace: str,
    count: int = 1,
) -> dict[str, Any]:
    """在指定块里做 find -> replace（先 GET 块文本，str.replace 后 PATCH 回写）。

    - count: 默认 1 只替换第一处，0 表示全部替换。
    - find 不能为空字符串。
    - 注意：会丢弃原有内联样式与超链接（同 docx_update_text）。
    """

    try:
        if not find:
            raise ValueError("find 不能为空字符串")
        client = await _get_client()
        get_resp = await client.request(
            "GET",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
        )
        block = get_resp.get("data", {}).get("block") or {}
        current = extract_text(block)
        if find not in current:
            return {
                "ok": True,
                "changed": False,
                "reason": "find 未在当前块文本中找到",
                "current": current,
            }
        new_text = current.replace(find, replace, count if count and count > 0 else -1)
        body = {
            "update_text_elements": {
                "elements": [{"text_run": {"content": new_text}}]
            }
        }
        patch_resp = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            json=body,
        )
        return {
            "ok": True,
            "changed": True,
            "old": current,
            "new": new_text,
            "block": patch_resp.get("data", {}).get("block") or patch_resp,
        }
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_delete_children(
    document_id: str,
    parent_block_id: str,
    start_index: int,
    end_index: int,
) -> dict[str, Any]:
    """删除父块下 [start_index, end_index) 区间的子块。

    end_index 必须严格大于 start_index。索引以 docx_list_blocks 中 parent 的子块顺序为准。
    删除不可撤销，请先 list 一次确认要删的范围。
    """

    try:
        if end_index <= start_index:
            raise ValueError("end_index 必须大于 start_index")
        client = await _get_client()
        data = await client.request(
            "DELETE",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_block_id}/children/batch_delete",
            json={"start_index": start_index, "end_index": end_index},
        )
        return {"ok": True, "data": data.get("data") or data}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_search_blocks(
    document_id: str,
    keyword: str,
    max_items: int = 50,
) -> dict[str, Any]:
    """在文档内全文搜索包含 keyword 的块（本地匹配，不走飞书搜索 API）。

    返回字段同 docx_list_blocks，且只保留 preview 命中关键字的条目。
    适合"找到某句话所在的块" -> 再调 docx_update_text 改它的两步流程。
    """

    try:
        if not keyword:
            raise ValueError("keyword 不能为空")
        client = await _get_client()
        hits: list[dict[str, Any]] = []
        page_token: Optional[str] = None
        scanned = 0
        while True:
            params: dict[str, Any] = {"page_size": 500}
            if page_token:
                params["page_token"] = page_token
            data = await client.request(
                "GET",
                f"/open-apis/docx/v1/documents/{document_id}/blocks",
                params=params,
            )
            for block in data.get("data", {}).get("items", []) or []:
                scanned += 1
                text = extract_text(block)
                if keyword in text:
                    hits.append(
                        {
                            "block_id": block.get("block_id"),
                            "parent_id": block.get("parent_id"),
                            "block_type": block.get("block_type"),
                            "preview": text[:200],
                        }
                    )
                    if len(hits) >= max_items:
                        break
            if len(hits) >= max_items:
                break
            page_token = data.get("data", {}).get("page_token")
            if not page_token:
                break
        return {"ok": True, "scanned": scanned, "hits": len(hits), "items": hits}
    except Exception as e:
        return _wrap_error(e)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
