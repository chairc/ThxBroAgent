# 外部适配器测试

覆盖基础设施适配器的测试，包括供应方错误归一化与密钥安全失败行为。

## 目录内容

| 路径 | 覆盖点 |
| --- | --- |
| `test_smtp_sender.py` | SMTP 投递错误归一化与敏感信息不落日志 |
| `file_storage/` | MinIO / 腾讯 COS / 阿里 OSS 与存储工厂 |
| `llm/` | Anthropic 与 Gemini 协议适配 |
| `sso/` | 标准 OIDC 客户端与第三方登录固定适配器 |
