# infrastructure/persistence/automation/models

自动化任务 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── automation.py  # 自动化任务ORM模型: 定时任务 / 模板任务 / 任务执行记录
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `automation.py` | 自动化任务ORM模型: 定时任务 / 模板任务 / 任务执行记录 |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/automation/README.md](../README.md)
