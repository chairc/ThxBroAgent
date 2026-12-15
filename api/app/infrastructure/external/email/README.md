# infrastructure/external/email

面向应用通知端口的 SMTP 投递适配器。凭据由受保护的系统设置边界传入，且不会写入日志。

## 目录结构

```text
email/
├── __init__.py  # 包入口
└── smtp_sender.py  # SMTPEmailSender
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `smtp_sender.py` | `SMTPEmailSender`：读取 `EmailDeliveryConfig`，在线程中执行 SMTP/STARTTLS 投递并限制超时；失败统一抛出 `NotificationDeliveryError`，日志仅包含异常类型，不记录收件人、SMTP 响应或凭据 |

## 依赖与边界

- 实现 `domain/ports/notifications/delivery.py` 的 `EmailSender` 协议。
- 不得 import `interfaces` / `application` / `bootstrap`；超时与错误归一化在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
