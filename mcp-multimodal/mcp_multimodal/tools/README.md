# tools

MCP 工具实现与注册表。每个模块暴露一个 `register_*` 函数，使用统一签名
`(mcp, deps: ToolDependencies)`，依赖差异由 `ToolDependencies` 承载。

| 文件 | 工具/职责 | 依赖 |
|---|---|---|
| `base.py` | `ToolDependencies`、`ToolRegistrar`、`url_error`（公共注册契约与 URL 前置校验） | 截图服务 / BigModel 客户端 |
| `image_understand.py` | `vl_image_understand` | BigModel 客户端 |
| `browser_image.py` | `webpage_visual_analyse` | BigModel 客户端 + 截图服务 |
| `ocr_extract.py` | `ocr_extract` | BigModel 客户端 + URL 下载 |
| `speech2text.py` | `asr_speech2text` | BigModel 客户端 + URL 下载 |
| `video_analyse.py` | `video_analyse` | BigModel 客户端 |
| `pdf_parse.py` | `pdf_multimodal_parse` | BigModel 客户端 + PDF 渲染 |
| `ppt_parse.py` | `ppt_multimodal_parse` | BigModel 客户端 + PPTX 解析 |
| `image_create.py` | `image_create` | BigModel 客户端 |

约定：

- 所有文件类工具先经 `base.url_error` 做 URL 校验。
- 错误统一用 `core.tool_response.error_response` 返回 JSON。
- 新增工具：新建模块 → 在 `register_all_tools` 的 `ALL_TOOL_REGISTRARS` 注册。
- 不直接创建 httpx 客户端；连接池由 `infrastructure.http_client` 统一管理。
