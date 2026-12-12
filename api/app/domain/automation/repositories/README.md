# domain/automation/repositories

自动化任务仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── automation_repository.py  # 自动化任务仓储协议定义: 定时任务 / 模板任务 / 任务执行记录
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `automation_repository.py` | 自动化任务仓储协议定义: 定时任务 / 模板任务 / 任务执行记录 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/automation/README.md](../README.md)

`automation_repository.py` 排程仓储按需锁定单条任务。
