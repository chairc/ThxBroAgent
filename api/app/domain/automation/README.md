# domain/automation

自动化领域包：任务/例程模型、模板渲染与 Webhook 语义过滤。

## 目录结构

```text
automation/
├── __init__.py  # 包入口
├── routine_renderer.py  # Q5例程模板渲染器(纯函数,无IO): {{slot}}占位符填充与未填充槽位附注
├── webhook_semantic_filter.py  # Q4-C二级语义过滤: webhook事件"是否需要任务行动"轻量判定
├── models/  # 自动化任务与例程领域模型。
└── repositories/  # 自动化任务仓储协议。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `routine_renderer.py` | Q5例程模板渲染器(纯函数,无IO): {{slot}}占位符填充与未填充槽位附注；`{{weekday}}` 与未填充槽位提示按模板语言中英切换（开关关闭固定中文） |
| `webhook_semantic_filter.py` | Q4-C二级语义过滤: webhook事件"是否需要任务行动"轻量判定；判定提示词按任务指令语言选 `_ZH`/`_EN` 片段（开关关闭固定中文） |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 自动化任务与例程领域模型。 |
| [`repositories/`](./repositories/README.md) | 自动化任务仓储协议。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[domain/README.md](../README.md)
