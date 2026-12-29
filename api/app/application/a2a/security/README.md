# a2a/security

A2A 入站安全能力子包：来源认证、凭证管理与限流

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
auth.py
credentials.py
rate_limit.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `auth.py` | `A2AAuthMixin` | Bearer/API Key/HMAC 来源认证与目标 Bot 归属校验 |
| `credentials.py` | `A2ACredentialMixin` | 凭证签发（仅落哈希）、列表、吊销与权限校验 |
| `rate_limit.py` | `A2ARateLimitMixin` | Redis 固定窗口优先，超预算/故障降级本地令牌桶 |

## 依赖

- 跨业务域：`bots`、`errors`
- 领域层：是
- 基础设施：无（经 UoW / Redis 端口）
- 核心配置：是

## 使用方

`app/application/a2a/service.py`（`A2AInboundService` 组合本子包 Mixin）

## 扩展指引

- 新增安全职责 Mixin 放本子包并在 `service.py` 组合；跨 Mixin 共享常量/错误只依赖 `a2a/base.py`。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
