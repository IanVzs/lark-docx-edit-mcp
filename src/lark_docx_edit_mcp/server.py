"""lark-docx-edit-mcp 主入口（FastMCP）。

通过飞书 / Lark 开放平台 docx v1 block API 操作在线文档，提供块级 CRUD 与富文本保留能力。

环境变量：
- LARK_APP_ID                必填，飞书自建应用 App ID
- LARK_APP_SECRET            必填，飞书自建应用 App Secret
- LARK_DOMAIN                可选，默认 https://open.feishu.cn；海外为 https://open.larksuite.com
- LARK_USER_ACCESS_TOKEN     可选，静态用户 token；配置后优先使用（不会自动刷新）
- LARK_TOKEN_CACHE_DIR       可选，OAuth token 缓存目录，默认 ~/.lark_docx_edit_mcp
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from .block_helpers import (
    STYLE_TO_BLOCK_TYPE,
    build_code_block,
    build_divider_block,
    build_text_block,
    extract_elements,
    extract_text,
    get_block_field,
    replace_in_elements,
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
        domain = os.environ.get("LARK_DOMAIN", "https://open.feishu.cn")

        # 优先级: 静态 user token > OAuth 缓存 > tenant token
        static_user_token = os.environ.get("LARK_USER_ACCESS_TOKEN") or None
        oauth_store = None
        if not static_user_token:
            try:
                from .oauth import TokenStore  # 延迟导入避免循环

                store = TokenStore(app_id=app_id, domain=domain)
                if store.load():
                    oauth_store = store
            except Exception:
                oauth_store = None

        _client = LarkClient(
            app_id=app_id,
            app_secret=app_secret,
            domain=domain,
            user_access_token=static_user_token,
            oauth_store=oauth_store,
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


# ---------- 只读 ----------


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
async def docx_search_blocks(
    document_id: str,
    keyword: str,
    max_items: int = 50,
) -> dict[str, Any]:
    """在文档内本地匹配包含 keyword 的块（不走飞书搜索 API）。

    返回字段同 docx_list_blocks，只保留 preview 命中关键字的条目。
    典型用法：先 search 拿到 block_id → 再调 docx_update_text / docx_replace_text_in_block。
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


# ---------- 写入：更新 ----------


def _build_preserved_elements(
    old_elements: list[dict[str, Any]], new_text: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """基于旧 elements 的第一个 text_run 的 style，包一个新的 text_run。

    返回 (new_elements, meta)。meta 里包含 dropped_element_count 供 caller 提示。
    """

    first_text_run_style: dict[str, Any] = {}
    old_text_run_count = 0
    non_text_run_count = 0
    for el in old_elements:
        tr = el.get("text_run")
        if tr:
            old_text_run_count += 1
            if not first_text_run_style:
                first_text_run_style = dict(tr.get("text_element_style") or {})
        else:
            non_text_run_count += 1
    new_tr: dict[str, Any] = {"content": new_text}
    if first_text_run_style:
        new_tr["text_element_style"] = first_text_run_style
    new_elements = [{"text_run": new_tr}]
    meta = {
        "old_text_run_count": old_text_run_count,
        "old_non_text_run_count": non_text_run_count,
        "note": (
            "保留了第一个 text_run 的样式；其他 text_run 与 mention/link 未合并"
            if (old_text_run_count > 1 or non_text_run_count > 0)
            else "已复用原样式"
        ),
    }
    return new_elements, meta


@mcp.tool()
async def docx_update_text(
    document_id: str,
    block_id: str,
    new_text: str,
    preserve_style: bool = True,
) -> dict[str, Any]:
    """把某个块的文本整体替换成 new_text，默认保留原来第一个 text_run 的样式。

    - preserve_style=True（默认）：先 GET 拿原来 elements，复用第一个 text_run 的
      text_element_style（粗体/颜色/链接等）包装 new_text；原来若含 mention/多段
      style 会被合并成一个 text_run，其他 style 会丢失。返回 meta 里会提示情况。
    - preserve_style=False：直接写入无样式 plain text（原来的行为）。

    要精细控制多段样式请改用 docx_update_block_elements 传完整 elements。
    """

    try:
        client = await _get_client()
        meta: dict[str, Any] = {}
        if preserve_style:
            get_resp = await client.request(
                "GET",
                f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            )
            block = get_resp.get("data", {}).get("block") or {}
            old_elements = extract_elements(block)
            new_elements, meta = _build_preserved_elements(old_elements, new_text)
        else:
            new_elements = [{"text_run": {"content": new_text}}]
            meta = {"note": "preserve_style=False, 原样式已丢弃"}

        body = {"update_text_elements": {"elements": new_elements}}
        data = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            json=body,
        )
        return {
            "ok": True,
            "preserve_style": preserve_style,
            "meta": meta,
            "block": data.get("data", {}).get("block") or data,
        }
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_update_block_elements(
    document_id: str,
    block_id: str,
    elements: list[dict[str, Any]],
) -> dict[str, Any]:
    """把某个块的 elements 整体替换成传入的富结构（透传给飞书 update_text_elements）。

    每个 element 至少要有 text_run.content。text_element_style 支持字段：
        bold / italic / underline / strikethrough / inline_code / text_color /
        background_color / link.url 等，参考飞书开放平台文档。
    示例:
        [
          {"text_run": {"content": "hello ", "text_element_style": {"bold": true}}},
          {"text_run": {"content": "world", "text_element_style": {"text_color": 5}}}
        ]
    """

    try:
        if not elements:
            raise ValueError("elements 不能为空")
        client = await _get_client()
        body = {"update_text_elements": {"elements": elements}}
        data = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            json=body,
        )
        return {"ok": True, "block": data.get("data", {}).get("block") or data}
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
    """在指定块里做 find → replace，逐 element 就地替换，保留每个 text_run 的样式与超链接。

    - count: 默认 1 只替换第一处，0 或 -1 表示全部替换。
    - 只匹配单个 text_run 内部的文本；跨 element 边界的匹配无法命中，
      如遇跨 element 请改用 docx_update_text 或 docx_update_block_elements。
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
        old_elements = extract_elements(block)
        old_full = extract_text(block)
        new_elements, replaced = replace_in_elements(
            old_elements, find, replace, count
        )
        if replaced == 0:
            reason = "find 未命中"
            if find in old_full:
                reason = (
                    "find 存在于块的完整文本中，但跨越 element 边界（样式分段导致），"
                    "无法在保留样式的前提下替换；请改用 docx_update_text 或 docx_update_block_elements"
                )
            return {
                "ok": True,
                "changed": False,
                "reason": reason,
                "current_text": old_full,
            }
        body = {"update_text_elements": {"elements": new_elements}}
        patch_resp = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
            json=body,
        )
        return {
            "ok": True,
            "changed": True,
            "replaced": replaced,
            "block": patch_resp.get("data", {}).get("block") or patch_resp,
        }
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_batch_update_text(
    document_id: str,
    updates: list[dict[str, Any]],
    preserve_style: bool = True,
) -> dict[str, Any]:
    """一次性更新多个块的文本，走飞书 batch_update 接口，一次网络往返。

    updates 每一项：
        {"block_id": "...", "new_text": "..."}  或
        {"block_id": "...", "elements": [...]}   # 直接传富 elements 结构（优先级更高）

    preserve_style=True 时，对只提供 new_text 的项：先并发 GET 拿旧 elements，
    复用第一个 text_run 的样式（同 docx_update_text）。
    单次上限 200 项（飞书限制）。
    """

    try:
        if not updates:
            raise ValueError("updates 不能为空")
        if len(updates) > 200:
            raise ValueError("飞书 batch_update 单次最多 200 项，请分批调用")
        client = await _get_client()

        # 预处理：需要 preserve_style 且未直接给 elements 的，先并发 GET 拿旧 elements
        need_fetch_ids: list[tuple[int, str]] = []
        prepared: list[dict[str, Any]] = [{} for _ in updates]
        for i, u in enumerate(updates):
            block_id = u.get("block_id")
            if not block_id:
                raise ValueError(f"updates[{i}] 缺少 block_id")
            if "elements" in u and u["elements"] is not None:
                prepared[i] = {"block_id": block_id, "elements": u["elements"]}
                continue
            new_text = u.get("new_text")
            if new_text is None:
                raise ValueError(f"updates[{i}] 需要 elements 或 new_text 之一")
            if preserve_style:
                need_fetch_ids.append((i, block_id))
                prepared[i] = {"block_id": block_id, "_pending_new_text": new_text}
            else:
                prepared[i] = {
                    "block_id": block_id,
                    "elements": [{"text_run": {"content": new_text}}],
                }

        if need_fetch_ids:
            async def _fetch_old(bid: str) -> list[dict[str, Any]]:
                resp = await client.request(
                    "GET",
                    f"/open-apis/docx/v1/documents/{document_id}/blocks/{bid}",
                )
                return extract_elements(resp.get("data", {}).get("block") or {})

            old_lists = await asyncio.gather(
                *(_fetch_old(bid) for _, bid in need_fetch_ids)
            )
            for (i, _bid), old_els in zip(need_fetch_ids, old_lists):
                new_text = prepared[i].pop("_pending_new_text")
                new_els, _meta = _build_preserved_elements(old_els, new_text)
                prepared[i]["elements"] = new_els

        requests_body = [
            {
                "block_id": item["block_id"],
                "update_text_elements": {"elements": item["elements"]},
            }
            for item in prepared
        ]
        data = await client.request(
            "PATCH",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/batch_update",
            json={"requests": requests_body},
        )
        return {
            "ok": True,
            "count": len(requests_body),
            "data": data.get("data") or data,
        }
    except Exception as e:
        return _wrap_error(e)


# ---------- 写入：追加 ----------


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
async def docx_append_code_block(
    document_id: str,
    parent_block_id: str,
    code: str,
    language: str = "plaintext",
    wrap: bool = True,
    index: int = -1,
) -> dict[str, Any]:
    """在父块下追加一个代码块（block_type=14）。

    - language: 常用字符串 (python/go/typescript/bash/sql/...) 或直接飞书 int 枚举。
    - wrap: 是否软换行显示，默认 True。
    - index: 插入位置，-1 = 末尾。
    """

    try:
        client = await _get_client()
        child = build_code_block(code, language=language, wrap=wrap)
        data = await client.request(
            "POST",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_block_id}/children",
            json={"index": index, "children": [child]},
        )
        return {"ok": True, "data": data.get("data") or data}
    except Exception as e:
        return _wrap_error(e)


@mcp.tool()
async def docx_append_divider(
    document_id: str,
    parent_block_id: str,
    index: int = -1,
) -> dict[str, Any]:
    """在父块下追加一条分割线（block_type=22）。"""

    try:
        client = await _get_client()
        data = await client.request(
            "POST",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_block_id}/children",
            json={"index": index, "children": [build_divider_block()]},
        )
        return {"ok": True, "data": data.get("data") or data}
    except Exception as e:
        return _wrap_error(e)


# ---------- 写入：删除 ----------


@mcp.tool()
async def docx_delete_children(
    document_id: str,
    parent_block_id: str,
    start_index: int,
    end_index: int,
) -> dict[str, Any]:
    """删除父块下 [start_index, end_index) 区间的子块（按位置）。

    end_index 必须严格大于 start_index。索引以 docx_list_blocks 中 parent 的子块顺序为准。
    删除不可撤销，请先 list 一次确认要删的范围；对单块建议用 docx_delete_block(block_id)。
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
async def docx_delete_block(
    document_id: str,
    block_id: str,
) -> dict[str, Any]:
    """按 block_id 删除单个块（自动定位 parent 与 index，再走 batch_delete）。

    比 docx_delete_children 更安全：不用担心索引漂移，也不会误删邻近块。
    不能删除文档根 (block_id == document_id)。
    """

    try:
        if block_id == document_id:
            raise ValueError("不能删除文档根节点")
        client = await _get_client()

        get_resp = await client.request(
            "GET",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{block_id}",
        )
        block = get_resp.get("data", {}).get("block") or {}
        parent_id = block.get("parent_id")
        if not parent_id:
            raise RuntimeError(f"block {block_id} 未返回 parent_id，无法定位删除位置")

        target_index: Optional[int] = None
        cursor: Optional[str] = None
        scanned = 0
        base_offset = 0
        while True:
            params: dict[str, Any] = {"page_size": 500}
            if cursor:
                params["page_token"] = cursor
            children_resp = await client.request(
                "GET",
                f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_id}/children",
                params=params,
            )
            items = children_resp.get("data", {}).get("items", []) or []
            for i, child in enumerate(items):
                scanned += 1
                if child.get("block_id") == block_id:
                    target_index = base_offset + i
                    break
            if target_index is not None:
                break
            base_offset += len(items)
            cursor = children_resp.get("data", {}).get("page_token")
            if not cursor:
                break

        if target_index is None:
            raise RuntimeError(
                f"block {block_id} 在 parent {parent_id} 的子块列表中未找到（扫描 {scanned} 个）"
            )

        del_resp = await client.request(
            "DELETE",
            f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_id}/children/batch_delete",
            json={"start_index": target_index, "end_index": target_index + 1},
        )
        return {
            "ok": True,
            "parent_id": parent_id,
            "deleted_index": target_index,
            "data": del_resp.get("data") or del_resp,
        }
    except Exception as e:
        return _wrap_error(e)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
