# domain/ports/notifications

一次性验证码与出站邮件/短信投递的端口定义，具体实现位于基础设施适配器层。

## 目录结构

```text
notifications/
├── __init__.py  # 包入口
├── challenges.py  # 一次性验证码模型与存储端口
└── delivery.py  # 邮件/短信投递协议与配置
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `challenges.py` | `VerificationChallenge`（渠道 / 用途 / 摘要 / 过期 / 最大尝试次数）与 `VerificationChallengeStore` 协议（`create` 冷却判定、`verify` 原子校验并消费） |
| `delivery.py` | `EmailSender` / `SmsSender` 投递协议、`EmailDeliveryConfig`（SMTP 连接配置）、`NotificationDeliveryError`（不携带供应方细节的归一化失败） |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/storage/redis_challenge_store.py` 与 `infrastructure/external/email/smtp_sender.py`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
