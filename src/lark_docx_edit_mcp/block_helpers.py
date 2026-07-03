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


# 用户传入的简易 style 名 -> block_type（文本类）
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
    "todo": BLOCK_TYPE_TODO,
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
    BLOCK_TYPE_CODE: "code",
}


# 飞书 code block language 枚举（常用），值参考飞书 open api 文档
# 不在表内的语言可以直接传 int
CODE_LANGUAGE_MAP: dict[str, int] = {
    "plaintext": 1, "plain": 1, "text": 1,
    "abap": 2,
    "ada": 3,
    "apache": 4,
    "apex": 5,
    "assembly": 6,
    "bash": 7,
    "csharp": 8, "cs": 8, "c#": 8,
    "cpp": 9, "c++": 9, "cxx": 9,
    "c": 10,
    "cobol": 11,
    "css": 12,
    "coffeescript": 13,
    "d": 14,
    "dart": 15,
    "delphi": 16,
    "django": 17,
    "dockerfile": 18, "docker": 18,
    "erlang": 19,
    "fortran": 20,
    "foxpro": 21,
    "go": 22, "golang": 22,
    "groovy": 23,
    "html": 24,
    "htmlbars": 25,
    "http": 26,
    "haskell": 27,
    "json": 28,
    "java": 29,
    "javascript": 30, "js": 30,
    "julia": 31,
    "kotlin": 32, "kt": 32,
    "latex": 33, "tex": 33,
    "lisp": 34,
    "logo": 35,
    "lua": 36,
    "matlab": 37,
    "makefile": 38, "make": 38,
    "markdown": 39, "md": 39,
    "nginx": 40,
    "objectivec": 41, "objective-c": 41, "objc": 41,
    "openedgeabl": 42,
    "php": 43,
    "perl": 44,
    "postscript": 45,
    "powershell": 46, "ps": 46, "ps1": 46,
    "prolog": 47,
    "protobuf": 48, "proto": 48,
    "python": 49, "py": 49,
    "r": 50,
    "rpg": 51,
    "ruby": 52, "rb": 52,
    "rust": 53, "rs": 53,
    "sas": 54,
    "scss": 55,
    "sql": 56,
    "scala": 57,
    "scheme": 58,
    "scratch": 59,
    "shell": 60, "sh": 60, "zsh": 60,
    "swift": 61,
    "thrift": 62,
    "typescript": 63, "ts": 63,
    "vbscript": 64,
    "visualbasic": 65, "vb": 65,
    "xml": 66,
    "yaml": 67, "yml": 67,
    "cmake": 68,
    "diff": 69,
    "gherkin": 70,
    "graphql": 71,
    "opengl": 72, "glsl": 72,
    "properties": 73,
    "solidity": 74, "sol": 74,
    "toml": 75,
}


def _normalize_style(style: str) -> int:
    key = style.lower().strip()
    if key not in STYLE_TO_BLOCK_TYPE:
        raise ValueError(
            f"unsupported style {style!r}; available: {sorted(STYLE_TO_BLOCK_TYPE)}"
        )
    return STYLE_TO_BLOCK_TYPE[key]


def _normalize_language(language: str | int) -> int:
    if isinstance(language, int):
        return language
    key = str(language).lower().strip()
    if key in CODE_LANGUAGE_MAP:
        return CODE_LANGUAGE_MAP[key]
    raise ValueError(
        f"unknown code language {language!r}; either use one of "
        f"{sorted(set(CODE_LANGUAGE_MAP))} or pass an int enum directly"
    )


def build_text_block(text: str, *, style: str = "text") -> dict[str, Any]:
    """构造一个 plain text 块（无内联样式）用于 create children。

    style 支持 text/paragraph/p, h1..h9, bullet/ul, ordered/ol, quote, todo。
    """

    block_type = _normalize_style(style)
    field = BLOCK_TYPE_TO_FIELD.get(block_type)
    if field is None:
        raise ValueError(
            f"style {style!r} (block_type={block_type}) 暂不支持文本构造"
        )
    return {
        "block_type": block_type,
        field: {
            "elements": [{"text_run": {"content": text}}],
            "style": {},
        },
    }


def build_code_block(code: str, *, language: str | int = "plaintext", wrap: bool = True) -> dict[str, Any]:
    """构造一个代码块（block_type=14）。

    language 可以传字符串（python / go / typescript ...）或直接 int 枚举。
    wrap 控制是否自动换行显示。
    """

    lang_int = _normalize_language(language)
    return {
        "block_type": BLOCK_TYPE_CODE,
        "code": {
            "elements": [{"text_run": {"content": code}}],
            "style": {"language": lang_int, "wrap": wrap},
        },
    }


def build_divider_block() -> dict[str, Any]:
    """构造一个分割线块（block_type=22）。"""

    return {"block_type": BLOCK_TYPE_DIVIDER, "divider": {}}


def get_block_field(block: dict[str, Any] | None) -> tuple[str | None, dict[str, Any]]:
    """返回 (field_name, payload)，比如 ("text", {...}) / ("heading2", {...})。

    非文本类块返回 (None, {})。
    """

    if not isinstance(block, dict):
        return None, {}
    block_type = block.get("block_type")
    field = BLOCK_TYPE_TO_FIELD.get(block_type) if block_type is not None else None
    if not field:
        return None, {}
    payload = block.get(field) or {}
    return field, payload


def extract_elements(block: dict[str, Any] | None) -> list[dict[str, Any]]:
    """从 block JSON 抽取完整 elements 数组（含 text_run/mention/link 等）。

    非文本类块返回空列表。
    """

    _, payload = get_block_field(block)
    elements = payload.get("elements") or []
    return [e for e in elements if isinstance(e, dict)]


def extract_text(block: dict[str, Any] | None) -> str:
    """从 block JSON 抽取纯文本预览；非文本类块返回空字符串。

    合并所有 text_run 的 content；忽略 mention / equation 等非纯文本 element。
    """

    parts: list[str] = []
    for el in extract_elements(block):
        tr = el.get("text_run") or {}
        content = tr.get("content")
        if content:
            parts.append(content)
    return "".join(parts)


def replace_in_elements(
    elements: list[dict[str, Any]],
    find: str,
    replace: str,
    count: int = 1,
) -> tuple[list[dict[str, Any]], int]:
    """在原有 elements 上做 find→replace，尽量保留每个 text_run 的 style。

    - 仅在 **单个 text_run 内部** 命中时替换（跨 element 边界的匹配不处理）。
    - count = -1 或 0 表示全部替换；正数只替换前 N 次。
    - 返回 (new_elements, replaced_count)。
    """

    if not find:
        raise ValueError("find 不能为空")
    remaining = -1 if count in (0, -1) else count
    replaced = 0
    new_elements: list[dict[str, Any]] = []
    for el in elements:
        if remaining == 0:
            new_elements.append(el)
            continue
        tr = el.get("text_run")
        if not tr or not tr.get("content"):
            new_elements.append(el)
            continue
        content = tr["content"]
        if find not in content:
            new_elements.append(el)
            continue
        occurrences = content.count(find)
        take = occurrences if remaining < 0 else min(occurrences, remaining)
        new_content = content.replace(find, replace, take)
        new_tr = {**tr, "content": new_content}
        new_el = {**el, "text_run": new_tr}
        new_elements.append(new_el)
        replaced += take
        if remaining > 0:
            remaining -= take
    return new_elements, replaced
