# lark-docx-edit-mcp

一个通过 [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) 让 AI 助手（Cursor / Claude Desktop 等）**直接编辑飞书 / Lark 在线 docx 文档**的最小服务。

## 为什么存在

飞书官方 [`@larksuiteoapi/lark-mcp`](https://github.com/larksuite/lark-openapi-mcp) 明确写：

> ⚠️ **Document Editing**: Direct editing of Feishu cloud documents is not supported (only importing and reading are available)

官方 MCP 只能**建**新文档、**读**纯文本，不能改已有文档的块。本仓库补上写侧：直接调飞书开放平台 `docx v1 block` 系列 REST API，做块级 CRUD。

| 用途 | 官方 lark-mcp | **本项目** |
|---|---|---|
| 搜索 / 读取 / 导入 | ✅ | — |
| 列出块 / 定位 block_id | ❌ | ✅ |
| 改块文本（保留样式） | ❌ | ✅ |
| 追加段落 / 标题 / 列表 / 引用 / 待办 / **代码块** / **分割线** | ❌ | ✅ |
| **批量更新**（一次一堆块，走 batch_update） | ❌ | ✅ |
| **按 block_id 删除**（无需算 index） | ❌ | ✅ |

## 提供的 MCP 工具（12 个）

### 只读

| 工具 | 作用 |
|---|---|
| `docx_list_blocks` | 列出文档所有块（block_id / parent / type / 文本预览） |
| `docx_get_block` | 取单块原始 JSON + 纯文本预览 |
| `docx_search_blocks` | 按关键字本地扫描定位 block_id |

### 写入 —— 更新

| 工具 | 作用 | 保留样式 |
|---|---|---|
| `docx_update_text` | 把某块文本整体换成 `new_text` | 默认 preserve_style=True，复用原第一个 text_run 的样式 |
| `docx_replace_text_in_block` | 在块内 `find → replace` | ✅ 逐 element 就地替换，粗体 / 颜色 / 超链接不丢 |
| `docx_update_block_elements` | 传入完整 elements 富结构透传 | ✅ 完全由你控制 |
| `docx_batch_update_text` | 一次改多个块（走飞书 `batch_update`，一次网络往返） | ✅ 支持 preserve_style |

### 写入 —— 追加

| 工具 | 作用 |
|---|---|
| `docx_append_text_blocks` | 追加段落 / h1..h9 / bullet / ordered / quote / todo |
| `docx_append_code_block` | 追加代码块，`language` 支持 python/go/typescript/... 名字或直接 int 枚举 |
| `docx_append_divider` | 追加分割线 |

### 写入 —— 删除

| 工具 | 作用 |
|---|---|
| `docx_delete_children` | 删除 `[start_index, end_index)` 区间的子块 |
| `docx_delete_block` | **按 block_id 删除单块**（自动定位 parent + index，索引漂移安全） |

## 飞书应用准备

1. [飞书开放平台](https://open.feishu.cn/app) → 创建自建应用（或复用），记下 **App ID / App Secret**。
2. 「权限管理」加上：
   - `docx:document`（写操作必需）
   - `docx:document:readonly`（若只读可替代）
3. 发布版本，等生效。
4. 二选一：

   **A. 应用身份（默认，`tenant_access_token`）** —— 每个要改的文档都要把应用加为「可编辑」协作者。

   **B. 用户身份（`user_access_token`，推荐）** —— 跑一次 `python -m lark_docx_edit_mcp login`，之后能改**你本人可见的所有文档**，不用挨个加协作者。
      - 需要在飞书应用后台把 `http://127.0.0.1:8765/callback` 加到「重定向 URL 白名单」。

## 安装

要求 Python 3.10+。

```bash
git clone <repo-url> lark-docx-edit-mcp
cd lark-docx-edit-mcp
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

## 一次性登录（可选，推荐）

用户身份模式（B）需要跑一次登录，之后 tokens 自动 refresh：

```bash
export LARK_APP_ID=cli_xxxxxxxxxxxxxxxx
export LARK_APP_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
# 若海外: export LARK_DOMAIN=https://open.larksuite.com
.venv/bin/python -m lark_docx_edit_mcp login
```

浏览器会自动打开飞书授权页，授权后 tokens 存到 `~/.lark_docx_edit_mcp/tokens.json`（chmod 600）。

- `access_token` 每 2 小时到期，MCP server 启动或每次请求前**自动 refresh**（用 `refresh_token`）。
- `refresh_token` 有效期 30 天，过期后再跑一次 `login` 即可。

不跑 login 也可以，服务会自动 fallback 到 tenant_access_token 模式（应用身份）。

## 接入 MCP 客户端

以 Cursor 为例，在 `~/.cursor/mcp.json` 的 `mcpServers` 里加一项：

```json
{
  "mcpServers": {
    "lark-docx-edit": {
      "command": "/absolute/path/to/lark-docx-edit-mcp/.venv/bin/python",
      "args": ["-m", "lark_docx_edit_mcp"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "LARK_APP_ID": "cli_xxxxxxxxxxxxxxxx",
        "LARK_APP_SECRET": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "LARK_DOMAIN": "https://open.feishu.cn"
      }
    }
  }
}
```

完整模板见 [`examples/mcp.json.example`](examples/mcp.json.example)。Claude Desktop 等其他客户端结构类似。

### 环境变量

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `LARK_APP_ID` | ✔ | — | 飞书自建应用 App ID |
| `LARK_APP_SECRET` | ✔ | — | 飞书自建应用 App Secret |
| `LARK_DOMAIN` | ✘ | `https://open.feishu.cn` | 海外改 `https://open.larksuite.com` |
| `LARK_USER_ACCESS_TOKEN` | ✘ | 空 | 静态用户 token（**不会自动 refresh**，仅短期用） |
| `LARK_TOKEN_CACHE_DIR` | ✘ | `~/.lark_docx_edit_mcp` | OAuth 缓存目录 |
| `LARK_LOGIN_PORT` | ✘ | `8765` | login 时本地 OAuth 回调端口 |

**鉴权优先级**：静态 `LARK_USER_ACCESS_TOKEN` > OAuth 缓存（自动 refresh） > `tenant_access_token`。

## 文档 ID 怎么取

飞书 docx URL 形如：

```
https://<tenant>.feishu.cn/docx/RvKRdrQd1o6CZlxRYAnc2NxVnob
                              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ document_id
```

## 典型工作流

### 修改一句话（保留样式）

```
1. docx_search_blocks(doc_id, keyword="旧文本")   # 找 block_id
2. docx_replace_text_in_block(doc_id, block_id, find="旧文本", replace="新文本")
```

`replace_text_in_block` 会逐 element 就地替换 content，粗体 / 颜色 / 超链接全保留。

### 覆盖整块（保留主要样式）

```
docx_update_text(doc_id, block_id, new_text="全新内容")
# preserve_style=True 时：复用原来第一个 text_run 的 style
```

### 精细控制（多段样式 / 混合超链接）

```
docx_update_block_elements(doc_id, block_id, elements=[
  {"text_run": {"content": "hello ", "text_element_style": {"bold": true}}},
  {"text_run": {"content": "world", "text_element_style": {"link": {"url": "https://..."}}}}
])
```

### 一次改多个块（走 batch_update）

```
docx_batch_update_text(doc_id, updates=[
  {"block_id": "b1", "new_text": "text 1"},
  {"block_id": "b2", "new_text": "text 2"},
  {"block_id": "b3", "elements": [ /* 富结构 */ ]},
])
```

一次请求最多 200 项（飞书上限）。

### 追加内容

```
docx_append_text_blocks(doc_id, doc_id, ["小节标题"], style="h2")
docx_append_text_blocks(doc_id, doc_id, ["要点 1", "要点 2"], style="bullet")
docx_append_code_block(doc_id, doc_id, "print('hi')", language="python")
docx_append_divider(doc_id, doc_id)
```

### 删除

按 block_id（推荐，无索引漂移风险）：

```
docx_delete_block(doc_id, block_id)
```

按区间：

```
docx_delete_children(doc_id, parent_id, start_index=5, end_index=10)
```

## 支持的样式 / 语言

- `docx_append_text_blocks` 的 `style`：`text` / `p` / `h1..h9` / `bullet` / `ul` / `ordered` / `ol` / `quote` / `todo`
- `docx_append_code_block` 的 `language`（常见的，其他直接传 int）：
  `python` `javascript` `typescript` `java` `go` `rust` `c` `cpp` `csharp` `ruby` `php` `swift` `kotlin` `bash` `shell` `sql` `html` `css` `json` `yaml` `xml` `markdown` `toml` `dockerfile` `graphql` `plaintext` `r` `dart` `lua` `perl` `powershell` ...

## 常见错误码

| Code | 含义 | 处理 |
|---|---|---|
| `99991672` | 应用没开对应 scope | 应用后台 → 权限管理 → 加 `docx:document` |
| `1770032` | 应用对该文档无权限 | 加应用为文档协作者（可编辑），或改用 user 身份 |
| `1254040` | 编辑冲突 / 版本 | 等一下重试，或检查 document_revision_id |

## 已知限制

- `docx_update_text` 的 `preserve_style` 是"复用第一个 text_run 的 style"—— 原来若混合了多段样式或 mention，会被合并成一个 text_run；要精细控制请用 `docx_update_block_elements`。
- `docx_replace_text_in_block` 只匹配 **单个 text_run 内部** 的 find，跨 element 边界不会命中（会返回 `changed=False` 并给出提示）。
- 不支持表格 / 多维表 / 图片 / 文件块的创建（结构复杂，欢迎 PR）。
- 飞书单次创建子块上限 50，`batch_update` 上限 200（工具内已强校验）。

## Roadmap

- [ ] 表格 / 图片块的创建
- [ ] `docx_move_block`
- [ ] 错误码 → 中文诊断映射（少一步 google）
- [ ] mock 测试 + CI

## 开发

```bash
pip install -e ".[dev]"
python -c "from lark_docx_edit_mcp import server; import asyncio; asyncio.run(server.mcp.list_tools())"
```

代码风格：

- Python 3.10+，异步 I/O 走 `httpx.AsyncClient`
- 新增 MCP 工具：加到 `src/lark_docx_edit_mcp/server.py`，用 `@mcp.tool()` 装饰
- block_type 相关的常量与构造器放 `src/lark_docx_edit_mcp/block_helpers.py`
- OAuth 相关放 `src/lark_docx_edit_mcp/oauth.py`

## License

[MIT](LICENSE)
