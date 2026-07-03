# lark-docx-edit-mcp

一个通过 [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) 让 AI 助手（Cursor / Claude Desktop / 其他 MCP 客户端）**直接编辑飞书 / Lark 在线 docx 文档**的最小服务。

## 为什么存在

飞书官方的 [`@larksuiteoapi/lark-mcp`](https://github.com/larksuite/lark-openapi-mcp) 明确说明：

> ⚠️ **Document Editing**: Direct editing of Feishu cloud documents is not supported (only importing and reading are available)

也就是说，官方 MCP 只能**新建**文档（把 markdown 导入成新文档）和**读**文档纯文本，无法在已有文档上做块级修改。本仓库补上这块能力，直接封装飞书开放平台 `docx v1 block` 系列 REST API：

| 用途 | 官方 lark-mcp | **本项目** |
|---|---|---|
| 搜索文档 | ✅ | — |
| 读取文档纯文本 | ✅ | — |
| 导入 markdown 建新文档 | ✅ | — |
| **列出块 / 定位 block_id** | ❌ | ✅ |
| **改已有块的文本** | ❌ | ✅ |
| **追加段落 / 标题 / 列表 / 引用 / 待办** | ❌ | ✅ |
| **按索引删除子块区间** | ❌ | ✅ |

两者互补：读用官方 lark-mcp，写用本仓库。

## 提供的 MCP 工具

| 工具 | 行为 | 是否写入文档 |
|---|---|---|
| `docx_list_blocks` | 列出文档所有块（block_id / parent / type / 文本预览） | 否 |
| `docx_get_block` | 取单块原始 JSON + 纯文本预览 | 否 |
| `docx_search_blocks` | 按关键字本地匹配块（拿到 block_id 后再去改） | 否 |
| `docx_update_text` | 把某个块的文本整体替换成 `new_text` | **是** |
| `docx_replace_text_in_block` | 在指定块里 `find -> replace` | **是** |
| `docx_append_text_blocks` | 在父块下追加段落 / 标题 / 列表项 / 引用 / 待办 | **是** |
| `docx_delete_children` | 删除父块下 `[start_index, end_index)` 区间的子块 | **是** |

> 改文本类工具目前是纯文本替换，会丢弃原有内联样式和超链接。要保留富文本请自行组装 `update_text_elements`。

底层调用的飞书 API：

- `GET  /open-apis/docx/v1/documents/:doc_id/blocks`
- `GET  /open-apis/docx/v1/documents/:doc_id/blocks/:block_id`
- `PATCH  /open-apis/docx/v1/documents/:doc_id/blocks/:block_id`
- `POST /open-apis/docx/v1/documents/:doc_id/blocks/:block_id/children`
- `DELETE /open-apis/docx/v1/documents/:doc_id/blocks/:block_id/children/batch_delete`

## 飞书应用准备

1. 在 [飞书开放平台](https://open.feishu.cn/app) 创建自建应用（或复用已有的），记下 **App ID** 和 **App Secret**。
2. 「权限管理」里添加：
   - **创建及编辑新版文档** `docx:document`（写操作必需）
   - **查看新版文档** `docx:document:readonly`（若只读可用它替代）
3. 发布应用版本并等待生效。
4. **把应用加为要编辑文档的协作者**：
   - 打开目标文档 → 分享 → 输入 App ID 或应用名 → 权限选「可编辑」。
   - 知识库下的文档：把应用加入对应 Wiki 空间并给编辑权限。
5. （可选）如果应用之前从未被分享过，需在应用后台确认「可被分享」已勾选。

> **权限模式**：本服务默认走 **tenant_access_token**（应用身份）。这意味着每个要写的文档都要走一次上面第 4 步的授权。如果你的场景是「AI 只操作我自己能看到的文档」，可以走 `LARK_USER_ACCESS_TOKEN` 用户身份模式（见下文环境变量）。

## 安装

要求 Python 3.10+。

```bash
git clone <repo-url> lark-docx-edit-mcp
cd lark-docx-edit-mcp
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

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

参考模板见 [`examples/mcp.json.example`](examples/mcp.json.example)。

Claude Desktop / 其他 MCP 客户端结构类似，把 `command` / `args` / `env` 放进各自的配置文件即可。

### 环境变量

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `LARK_APP_ID` | ✔ | — | 飞书自建应用 App ID，形如 `cli_xxxxxxxxxxxxxxxx` |
| `LARK_APP_SECRET` | ✔ | — | 飞书自建应用 App Secret |
| `LARK_DOMAIN` | ✘ | `https://open.feishu.cn` | 海外环境改 `https://open.larksuite.com` |
| `LARK_USER_ACCESS_TOKEN` | ✘ | 空 | 提供后优先使用用户身份，跳过 tenant token 流程 |

## 文档 ID 怎么取

飞书 docx 的 URL 形如：

```
https://<tenant>.feishu.cn/docx/RvKRdrQd1o6CZlxRYAnc2NxVnob
                              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ 这个就是 document_id
```

## 典型工作流

### 修改一句话

```
1. docx_search_blocks(document_id, keyword="旧文本")   # 找到 block_id
2. docx_replace_text_in_block(document_id, block_id, find="旧文本", replace="新文本")
```

### 在文档末尾追加一段

```
docx_append_text_blocks(
    document_id="...",
    parent_block_id="<same as document_id>",   # 加在文档根
    texts=["这是新增的一段"],
    style="text",
)
```

### 加一个二级标题 + 三个要点

```
docx_append_text_blocks(document_id, document_id, ["小节标题"], style="h2")
docx_append_text_blocks(document_id, document_id, ["要点 1", "要点 2", "要点 3"], style="bullet")
```

支持的 `style`：`text` / `p` / `h1..h9` / `bullet` / `ul` / `ordered` / `ol` / `quote` / `todo`。

## 手动 smoke test

```bash
LARK_APP_ID=... LARK_APP_SECRET=... LARK_DOMAIN=https://open.feishu.cn \
  .venv/bin/python - <<'PY'
import asyncio, os
from lark_docx_edit_mcp.lark_client import LarkClient

async def main():
    c = LarkClient(os.environ["LARK_APP_ID"], os.environ["LARK_APP_SECRET"], domain=os.environ["LARK_DOMAIN"])
    r = await c.request("GET", f"/open-apis/docx/v1/documents/<DOC_ID>/blocks", params={"page_size": 5})
    print(r)
    await c.aclose()

asyncio.run(main())
PY
```

## 常见错误码速查

| Code | 含义 | 处理 |
|---|---|---|
| `99991672` | 应用没开对应 scope | 到开放平台 → 权限管理 → 加 `docx:document` |
| `1770032` | 应用对该文档无权限 | 把应用加为文档协作者（可编辑） |
| `1254030` / `1254040` | 权限受限 / 编辑冲突 | 检查文档协作者、版本状态 |

## 已知限制

- 改文本目前是 plain text，会丢失原有内联样式（粗体 / 颜色 / 超链接）。
- 尚未封装表格 / 多维表 / 图片 / 文件 / 代码块创建（要用 `POST children` 传对应 `block_type` 结构，欢迎 PR）。
- 飞书单次创建子块上限 50，工具内已强校验。
- tenant_access_token 模式下，被编辑的文档必须先加应用为「可编辑」协作者。

## Roadmap

- [ ] 支持富文本 elements 透传（保留样式 / 超链接 / mention）
- [ ] 支持代码块 / 表格 / 图片块的创建
- [ ] `docx_move_block` / `docx_batch_update`
- [ ] `LARK_USER_ACCESS_TOKEN` 通过内置 OAuth 命令直接登录并缓存

## 开发

```bash
pip install -e .
python -c "from lark_docx_edit_mcp import server; print(server.mcp.name)"
```

代码风格建议：

- Python 3.10+，异步 I/O 走 `httpx.AsyncClient`
- 新增 MCP 工具：加到 `src/lark_docx_edit_mcp/server.py`，用 `@mcp.tool()` 装饰
- block_type 相关的常量放 `src/lark_docx_edit_mcp/block_helpers.py`

## License

[MIT](LICENSE)
