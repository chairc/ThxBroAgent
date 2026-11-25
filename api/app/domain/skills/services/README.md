# domain/skills/services

技能领域服务与脚本增量同步。

## 目录结构

```text
services/
├── __init__.py  # 包入口
├── script_sync.py  # 技能脚本→沙箱增量同步(领域服务, runner任务路径与沙箱预热池共用)。
└── skill_service.py  # Skills领域服务 - 技能查询、匹配与提示词生成的核心业务逻辑
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `script_sync.py` | 技能脚本→沙箱增量同步(领域服务, runner任务路径与沙箱预热池共用)。 |
| `skill_service.py` | Skills领域服务 - 技能查询、匹配与提示词生成的核心业务逻辑 |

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
- 上层包：[domain/skills/README.md](../README.md)
