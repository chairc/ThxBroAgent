# domain/skills/authoring

技能包解析与 SKILL.md 规范校验。

## 目录结构

```text
authoring/
├── __init__.py  # 包入口
├── package_parser.py  # 技能包解析与安全校验(上传/迁移共用)
└── spec_validator.py  # SKILL.md 规范校验(对齐 agentskills.io 开放标准与 Hermes _AUTHORING_STANDARDS)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `package_parser.py` | 技能包解析与安全校验(上传/迁移共用) |
| `spec_validator.py` | SKILL.md 规范校验(对齐 agentskills.io 开放标准与 Hermes _AUTHORING_STANDARDS) |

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
