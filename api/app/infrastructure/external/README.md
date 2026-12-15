# infrastructure/external

外部能力适配器包：LLM、搜索、浏览器、沙箱、对象存储、SSO、消息队列等。

## 目录结构

```text
external/
├── __init__.py  # 包入口
├── browser/  # 浏览器自动化适配：Playwright/CDP、无障碍树、对话框与视觉点击兜底。
├── email/  # SMTP 邮件投递适配器。
├── file_storage/  # 对象存储适配：MinIO / 腾讯 COS / 阿里 OSS 与工厂。
├── health_checker/  # Postgres / Redis 健康检查实现。
├── image/  # 图片附件压缩。
├── json_parser/  # 修复式 JSON 解析实现。
├── llm/  # LLM / Embedding 适配：OpenAI 兼容、Anthropic、Gemini、Ollama 与异常类型。
├── message_queue/  # Redis Stream 消息队列实现。
├── sandbox/  # 沙箱实现与调度：Docker/本地节点、预热池、清理、Standalone/Swarm。
├── search/  # 搜索与正文抓取适配：SearXNG、DeepSeek、降级策略。
├── sso/  # 标准 OIDC 客户端。
├── task/  # Redis 任务注册表（多 Worker 共享）。
└── task_callback/  # Redis Stream 异步任务回调实现。
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`browser/`](./browser/README.md) | 浏览器自动化适配：Playwright/CDP、无障碍树、对话框与视觉点击兜底。 |
| [`email/`](./email/README.md) | SMTP 邮件投递适配器，归一化投递异常并限制发送超时。 |
| [`file_storage/`](./file_storage/README.md) | 对象存储适配：MinIO / 腾讯 COS / 阿里 OSS 与工厂。 |
| [`health_checker/`](./health_checker/README.md) | Postgres / Redis 健康检查实现。 |
| [`image/`](./image/README.md) | 图片附件压缩。 |
| [`json_parser/`](./json_parser/README.md) | 修复式 JSON 解析实现。 |
| [`llm/`](./llm/README.md) | LLM / Embedding 适配：OpenAI 兼容、Anthropic、Gemini、Ollama 与异常类型。 |
| [`message_queue/`](./message_queue/README.md) | Redis Stream 消息队列实现。 |
| [`sandbox/`](./sandbox/README.md) | 沙箱实现与调度：Docker/本地节点、预热池、清理、Standalone/Swarm。 |
| [`search/`](./search/README.md) | 搜索与正文抓取适配：SearXNG、DeepSeek、降级策略。 |
| [`sso/`](./sso/README.md) | 标准 OIDC 客户端。 |
| [`task/`](./task/README.md) | Redis 任务注册表（多 Worker 共享）。 |
| [`task_callback/`](./task_callback/README.md) | Redis Stream 异步任务回调实现。 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)
