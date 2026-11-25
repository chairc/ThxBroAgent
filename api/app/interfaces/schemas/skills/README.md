# interfaces/schemas/skills

技能中心请求/响应 Schema。

## 目录结构

```text
skills/
├── __init__.py  # 包入口
└── skill_catalog.py  # 技能中心请求/响应Schema
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `skill_catalog.py` | 技能中心请求/响应Schema |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/schemas/README.md](../README.md)
