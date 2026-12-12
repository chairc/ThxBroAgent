# domain/automation/models

自动化任务与例程领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── automation.py  # 自动化任务领域模型: 定时任务 / 模板任务 / 任务执行记录 + 调度/触发/状态枚举
└── routine.py  # Q5例程领域模型: 成功会话轨迹固化为可调度例程(轨迹→例程→复用)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `automation.py` | 自动化任务领域模型: 定时任务 / 模板任务 / 任务执行记录 + 调度/触发/状态枚举 |
| `routine.py` | Q5例程领域模型: 成功会话轨迹固化为可调度例程(轨迹→例程→复用) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/automation/README.md](../README.md)

`automation.py` 执行结果增加 waiting 以记录交还会话的轮次。
