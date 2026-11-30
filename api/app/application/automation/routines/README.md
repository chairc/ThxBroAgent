# automation/routines

例程服务

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `RoutineService` | Q5例程应用服务: 会话轨迹蒸馏→例程库管理(CRUD/启停)→触发绑定渲染 |

> 语言：`REPLY_LANGUAGE_MODE` 开启时，轨迹蒸馏提示词按轨迹语言选择 `ROUTINE_EXTRACTION_PROMPT_EN`（中文轨迹用 `_ZH`）并追加 `<working_language>` 块，例程标题/描述跟随用户语言；关闭时固定中文模板、原样不变。

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/automation.py`、`app/interfaces/http/automation/routine_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
