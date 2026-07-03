# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-07-02

### Added

- Initial release. Feishu / Lark docx MCP server with block-level CRUD.
- MCP tools:
  - `docx_list_blocks` — list every block in a docx with id / parent / type / preview.
  - `docx_get_block` — fetch a single block's raw JSON.
  - `docx_search_blocks` — local keyword scan to locate `block_id`.
  - `docx_update_text` — overwrite a block's plain-text content.
  - `docx_replace_text_in_block` — in-block `find -> replace`.
  - `docx_append_text_blocks` — append paragraph / heading / list / quote / todo blocks under a parent.
  - `docx_delete_children` — delete children in `[start_index, end_index)`.
- Auth: tenant_access_token by default; `LARK_USER_ACCESS_TOKEN` opt-in.
- Domain switch via `LARK_DOMAIN` for `open.feishu.cn` vs `open.larksuite.com`.
