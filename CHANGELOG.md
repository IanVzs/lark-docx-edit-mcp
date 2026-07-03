# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-07-03

### Added

- **Rich-text preservation**:
  - `docx_update_text` 增加 `preserve_style: bool = True`，默认复用原第一个 text_run 的样式。
  - `docx_replace_text_in_block` 改为逐 element 就地替换 `content`，粗体 / 颜色 / 超链接 / mention 不再被抹除。
  - 新增 `docx_update_block_elements`：直接透传完整 elements 富结构。
- **Batch update**:
  - 新增 `docx_batch_update_text`，一次请求更新多个块（走飞书 `batch_update`，最多 200 项）。
- **More block types**:
  - 新增 `docx_append_code_block`（block_type=14，支持 30+ 语言字符串或 int 枚举）。
  - 新增 `docx_append_divider`（block_type=22）。
  - `block_helpers` 新增 `build_code_block` / `build_divider_block` / `extract_elements` / `replace_in_elements` 工具函数与 `CODE_LANGUAGE_MAP`。
- **Delete by block_id**:
  - 新增 `docx_delete_block(document_id, block_id)`：自动定位 parent 与 index，避免索引漂移误删。
- **OAuth 用户身份**:
  - 新增 `oauth.py` 模块与 `TokenStore` 类。
  - CLI: `python -m lark_docx_edit_mcp login` 走一次 OAuth Authorization Code 流程，tokens 缓存到 `~/.lark_docx_edit_mcp/tokens.json`（chmod 600）。
  - `LarkClient` 支持 `oauth_store` 参数，快过期时自动用 `refresh_token` 换新 `access_token`。
  - 鉴权优先级：静态 `LARK_USER_ACCESS_TOKEN` > OAuth store > tenant_access_token。
- Package export：`__init__.py` 现在 export `LarkClient` / `LarkAPIError`。

### Changed

- 版本号 0.1.0 → 0.2.0。
- `__main__.py` 支持子命令：`python -m lark_docx_edit_mcp` 起 MCP server；`... login` 触发 OAuth；`... --help` 打印帮助。

## [0.1.0] - 2026-07-02

### Added

- Initial release. Feishu / Lark docx MCP server with block-level CRUD.
- 7 tools: `docx_list_blocks` / `docx_get_block` / `docx_search_blocks` /
  `docx_update_text` / `docx_replace_text_in_block` / `docx_append_text_blocks` /
  `docx_delete_children`.
- Auth: tenant_access_token by default; static `LARK_USER_ACCESS_TOKEN` opt-in.
- Domain switch via `LARK_DOMAIN`.
