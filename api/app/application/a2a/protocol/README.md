# a2a/protocol

A2A 入站协议能力子包：Agent Card、任务编排与执行

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
card.py
execution.py
tasks.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `card.py` | `A2ACardMixin` | 能力声明与执行配置同源生成 Agent Card |
| `tasks.py` | `A2AProtocolMixin` | 提交幂等、并发上限、查询隔离、启动恢复与清理 |
| `execution.py` | `A2AExecutionMixin` | 租约领取/接管、心跳续租、消费 chat 与条件落终态 |

## 依赖

- 跨业务域：`bots`、`errors`、`sessions`
- 领域层：是
- 基础设施：无（经 UoW 端口）
- 核心配置：是

## 使用方

`app/application/a2a/service.py`（`A2AInboundService` 组合本子包 Mixin）

## 扩展指引

- 新增协议阶段放本子包并在 `service.py` 组合；跨 Mixin 共享常量/错误只依赖 `a2a/base.py`。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
