# sessions/recall

会话召回

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `SessionRecallHit`、`SessionRecallService` | 跨会话全文召回应用服务(L3, 双形态升级方案轨道三M2) |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/agents/task/factory.py`、`app/domain/agents/tools/session_recall.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`SessionRecallService.recall` 以当前会话解析分支家族（源会话、兄弟分叉、下游分叉与 Worker 派生会话）并整体排除，`include_current=true` 仅放行当前会话自身；血缘解析失败时 fail-closed 返回空结果。
