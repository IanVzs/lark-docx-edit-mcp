"""飞书 docx block 常用构造助手与 block_type 映射。

参考: https://open.larksuite.com/document/ukTMukTMukTM/uUDN04SN0QjL1QDN/document-docx/docx-overview
"""

from __future__ import annotations

from typing import Any


# block_type 枚举（只覆盖常用）
BLOCK_TYPE_PAGE = 1
BLOCK_TYPE_TEXT = 2
BLOCK_TYPE_HEADING1 = 3
BLOCK_TYPE_HEADING2 = 4
BLOCK_TYPE_HEADING3 = 5
BLOCK_TYPE_HEADING4 = 6
BLOCK_TYPE_HEADING5 = 7
BLOCK_TYPE_HEADING6 = 8
BLOCK_TYPE_HEADING7 = 9
BLOCK_TYPE_HEADING8 = 10
BLOCK_TYPE_HEADING9 = 11
BLOCK_TYPE_BULLET = 12
BLOCK_TYPE_ORDERED = 13
BLOCK_TYPE_CODE = 14
BLOCK_TYPE_QUOTE = 15
BLOCK_TYPE_TODO = 17
BLOCK_TYPE_DIVIDER = 22


# 用户传入的简易 style 名 -> block_type
STYLE_TO_BLOCK_TYPE: dict[str, int] = {
    "text": BLOCK_TYPE_TEXT,
    "paragraph": BLOCK_TYPE_TEXT,
    "p": BLOCK_TYPE_TEXT,
    "h1": BLOCK_TYPE_HEADING1,
    "h2": BLOCK_TYPE_HEADING2,
    "h3": BLOCK_TYPE_HEADING3,
    "h4": BLOCK_TYPE_HEADING4,
    "h5": BLOCK_TYPE_HEADING5,
    "h6": BLOCK_TYPE_HEADING6,
    "h7": BLOCK_TYPE_HEADING7,
    "h8": BLOCK_TYPE_HEADING8,
    "h9": BLOCK_TYPE_HEADING9,
    "heading1": BLOCK_TYPE_HEADING1,
    "heading2": BLOCK_TYPE_HEADING2,
    "heading3": BLOCK_TYPE_HEADING3,
    "bullet": BLOCK_TYPE_BULLET,
    "ul": BLOCK_TYPE_BULLET,
    "ordered": BLOCK_TYPE_ORDERED,
    "ol": BLOCK_TYPE_ORDERED,
    "quote": BLOCK_TYPE_QUOTE,
    "code": BLOCK_TYPE_CODE,
    "todo": BLOCK_TYPE_TODO,
    "divider": BLOCK_TYPE_DIVIDER,
}


# block_type -> 块内承载文本的子字段名
BLOCK_TYPE_TO_FIELD: dict[int, str] = {
    BLOCK_TYPE_TEXT: "text",
    BLOCK_TYPE_HEADING1: "heading1",
    BLOCK_TYPE_HEADING2: "heading2",
    BLOCK_TYPE_HEADING3: "heading3",
    BLOCK_TYPE_HEADING4: "heading4",
    BLOCK_TYPE_HEADING5: "heading5",
    BLOCK_TYPE_HEADING6: "heading6",
    BLOCK_TYPE_HEADING7: "heading7",
    BLOCK_TYPE_HEADING8: "heading8",
    BLOCK_TYPE_HEADING9: "heading9",
    BLOCK_TYPE_BULLET: "bullet",
    BLOCK_TYPE_ORDERED: "ordered",
    BLOCK_TYPE_QUOTE: "quote",
    BLOCK_TYPE_TODO: "todo",
}


def _normalize_style(style: str) -> int:
    key = style.lower().strip()
    if key not in STYLE_TO_BLOCK_TYPE:
        raise ValueError(
            f"unsupported style {style!r}; available: {sorted(STYLE_TO_BLOCK_TYPE)}"
        )
    return STYLE_TO_BLOCK_TYPE[key]


def build_text_block(text: str, *, style: str = "text") -> dict[str, Any]:
    """构造一个 plain text 块（无内联样式）用于 create children。

    style 支持 text/paragraph/p, h1..h9, bullet/ul, ordered/ol, quote, todo。
    code / divider 等结构有自己的字段，暂不在本助手内构造。
    """

    block_type = _normalize_style(style)
    field = BLOCK_TYPE_TO_FIELD.get(block_type)
    if field is None:
        raise ValueError(
            f"style {style!r} (block_type={block_type}) 暂不支持文本构造，请改用富 JSON"
        )
    return {
        "block_type": block_type,
        field: {
            "elements": [{"text_run": {"content": text}}],
            "style": {},
        },
    }


def extract_text(block: dict[str, Any] | None) -> str:
    """从 block JSON 抽取纯文本预览；非文本类块返回空字符串。"""

    if not isinstance(block, dict):
        return ""
    block_type = block.get("block_type")
    field = BLOCK_TYPE_TO_FIELD.get(block_type) if block_type is not None else None
    if not field:
        return ""
    payload = block.get(field) or {}
    elements = payload.get("elements") or []
    parts: list[str] = []
    for el in elements:
        if not isinstance(el, dict):
            continue
        tr = el.get("text_run") or {}
        content = tr.get("content")
        if content:
            parts.append(content)
    return "".join(parts)
