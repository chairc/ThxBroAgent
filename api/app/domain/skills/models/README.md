# domain/skills/models

技能、技能中心读模型与使用记录。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── skill.py  # Skills领域模型 - 技能核心数据结构，支持声明式元数据驱动的动态扩展
├── skill_catalog.py  # 技能中心领域模型 - 统一技能、版本、资源、用户状态与统计读模型
└── skill_usage.py  # 技能使用记录领域模型(C4效果回流)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `skill.py` | Skills领域模型 - 技能核心数据结构，支持声明式元数据驱动的动态扩展 |
| `skill_catalog.py` | 技能中心领域模型 - 统一技能、版本、资源、用户状态与统计读模型 |
| `skill_usage.py` | 技能使用记录领域模型(C4效果回流) |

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
