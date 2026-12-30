# a2a

A2A 入站请求编排：接收外部 Agent 调用，完成鉴权、幂等与会话执行转入

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py                         # 服务门面（组合各职责 Mixin）
base.py                            # 共享常量、协议错误、身份模型与后台任务辅助
security/                          # 认证、凭证与限流
    __init__.py
    auth.py                        # 来源认证、HMAC 校验与可运行版本复核
    credentials.py                 # 凭证签发/列表/吊销与管理权限
    rate_limit.py                  # 客户端限流与进程内令牌桶兜底
protocol/                          # Agent Card、编排与执行
    __init__.py
    card.py                        # Agent Card 发现入口
    tasks.py                       # 任务提交/状态查询、启动恢复与清理
    execution.py                   # 租约执行、心跳续租与终态落库
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `A2AInboundError`、`InboundIdentity`、`A2AInboundService` | A2A 入站服务门面（U5），保留原导入路径与签名 |
| `base.py` | `A2AInboundError`、`InboundIdentity`、`_spawn_background` | 跨 Mixin 共享错误、身份模型与进程级辅助；错误 `message` 用英文源，入站路由按请求语言渲染 |
| `security/auth.py` | `A2AAuthMixin` | Bearer/API Key/HMAC 来源认证与目标 Bot 归属校验 |
| `security/credentials.py` | `A2ACredentialMixin` | 凭证签发（仅落哈希）、列表、吊销与权限校验 |
| `security/rate_limit.py` | `A2ARateLimitMixin` | Redis 固定窗口优先，超预算/故障降级本地令牌桶 |
| `protocol/card.py` | `A2ACardMixin.get_agent_card` | 能力声明与执行配置同源生成 |
| `protocol/tasks.py` | `A2AProtocolMixin` | 提交幂等、并发上限、查询隔离、启动恢复与清理 |
| `protocol/execution.py` | `A2AExecutionMixin` | 租约领取/接管、心跳续租、消费 chat 与条件落终态 |

## 依赖

- 跨业务域：`bots`、`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/a2a.py`、`app/interfaces/http/a2a/a2a_inbound_routes.py`、`app/interfaces/http/bots/bot_routes.py`

## 扩展指引

- 新增用例方法加到对应职责 Mixin（安全职责放 `security/`，协议与执行职责放 `protocol/`）；请求/响应模型放 `models.py`；不新建平行服务或第二套执行逻辑。
- 各 Mixin 通过 `A2AInboundService` 组合访问实例状态；跨 Mixin 只依赖 `base.py` 的常量与错误类型，避免循环导入。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
