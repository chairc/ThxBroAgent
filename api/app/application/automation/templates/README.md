# automation/templates

模板任务

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
template_tasks.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `template_tasks.py` | `TemplateTaskMixin` | 模板任务子域：CRUD 与手动触发 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/automation/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
