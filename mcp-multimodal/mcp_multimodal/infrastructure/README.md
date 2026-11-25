# infrastructure

外部能力适配层，向上被 `tools` 使用，由 `app` 负责生命周期管理。

| 文件 | 职责 |
|---|---|
| `http_client.py` | 共享 httpx 连接池、超时与网络异常退避重试 |
| `bigmodel_client.py` | BigModel 视觉/视频/OCR/ASR/图像生成 API |
| `file_source.py` | 仅 http(s) URL 的流式下载、大小限制与页码解析 |
| `screenshot.py` | Playwright 单例浏览器与按请求截图 |

依赖边界：只依赖 `core` 与 `config`；不依赖 `tools`、`app`、`server`。
