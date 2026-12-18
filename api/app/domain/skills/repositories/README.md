# domain/skills/repositories

技能、技能中心与使用记录仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── skill_catalog_repository.py  # 技能中心仓储协议 - 统一技能/版本/资源/用户状态/统计的持久化抽象
├── skill_repository.py  # Skills仓库接口 - 定义技能持久化的抽象协议
└── skill_usage_repository.py  # 技能使用记录仓储协议(C4效果回流)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `skill_catalog_repository.py` | 技能中心仓储协议 - 统一技能/版本/资源/用户状态/统计的持久化抽象；`list_skills` 支持 `include_disabled` 过滤供后台分页查询 |
| `skill_repository.py` | Skills仓库接口 - 定义技能持久化的抽象协议 |
| `skill_usage_repository.py` | 技能使用记录仓储协议(C4效果回流) |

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
- 上层包：[domain/skills/README.md](../README.md)
