# infrastructure/persistence/skills/models

技能与技能中心 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── skill_catalog.py  # 技能中心ORM模型: skills / skill_versions / skill_assets / skill_user_states
└── skill_usage.py  # 技能使用记录表ORM模型(C4效果回流)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `skill_catalog.py` | 技能中心ORM模型: skills / skill_versions / skill_assets / skill_user_states |
| `skill_usage.py` | 技能使用记录表ORM模型(C4效果回流) |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 字段约束

- `skills.description`：`varchar(1000)`，与 `domain/skills/authoring/spec_validator.SKILL_DESCRIPTION_MAX_LENGTH` 一致；写入链路不得再按 200 字符截断（迁移 `0002skillsdesc`）。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/skills/README.md](../README.md)
