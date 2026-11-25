# a2a

A2A 入站请求编排：接收外部 Agent 调用，完成鉴权、幂等与会话执行转入

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `A2AInboundError`、`InboundIdentity`、`A2AInboundService` | A2A 入站服务（U5） |

## 依赖

- 跨业务域：`bots`、`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/a2a.py`、`app/interfaces/http/a2a/a2a_inbound_routes.py`、`app/interfaces/http/bots/bot_routes.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
