# memory/extraction

记忆抽取

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `MemoryExtractionService` | 会话终局记忆/技能自动提取(M3可选档, 方案§5.3后台自动提取+§5.4自动技能闭环合并) |

> 语言：`REPLY_LANGUAGE_MODE` 开启时，提取提示词按对话语言选择 `_EXTRACTION_PROMPT_ZH` / `_EN` 并追加 `<working_language>` 块，产出的记忆内容跟随用户语言；关闭时固定中文模板、原样不变。

## 依赖

- 跨业务域：`skills`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/domain/sessions/lifecycle/session_lifecycle_guard.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
