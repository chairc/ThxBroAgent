# agents/context

Bot 上下文与工具装配

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
bot.py
tools.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `bot.py` | `BotOrchestrationMixin` | Bot 编排 mixin：Bot 运行画像、群聊直呼、身份打标与模型派生 |
| `tools.py` | `AgentToolAssemblyMixin` | Agent 工具装配 mixin：MCP/A2A 权限过滤、知识库/文件库与本地 Shell 工具、技能加载 |

## 依赖

- 跨业务域：`bots`、`errors`、`skills`、`drive`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
