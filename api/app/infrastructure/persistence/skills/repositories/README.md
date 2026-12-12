# infrastructure/persistence/skills/repositories

技能与技能中心仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_skill_catalog_repository.py  # 技能中心仓储组合入口
├── skill_catalog_queries.py  # 技能目录查询、写入与审核
├── skill_version_assets.py  # 技能版本与资源读写
├── skill_user_state.py  # 用户技能状态读写
├── skill_catalog_stats.py  # 技能使用与状态统计
├── skill_catalog_mapping.py  # 数据库行与领域模型映射
├── db_skill_repository.py  # 基于数据库的统一技能仓储(实现 ISkillRepository, 供运行时 SkillService 使用)
├── db_skill_usage_repository.py  # 技能使用记录Postgres仓储实现(C4效果回流)
└── file_skill_repository.py  # SKILL.md frontmatter 解析与依赖门控辅助函数(供数据库仓储复用)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_skill_catalog_repository.py` | 实现 `SkillCatalogRepository` 端口并共享 UoW 数据库会话；组合多个能力 mixin，基类顺序要求 mixin 在抽象基类之前（否则抽象方法遮蔽实现导致实例化失败） |
| `skill_catalog_queries.py` | 技能目录查询、创建、更新、归档和审核查询；`get_by_name` 默认过滤归档，`include_archived=True` 用于创建前判重（归档行仍占用 `uq_skills_owner_name`） |
| `skill_version_assets.py` | 技能版本与版本资源读写 |
| `skill_user_state.py` | 用户安装、启用与收藏状态读写 |
| `skill_catalog_stats.py` | 技能使用量、用户状态和统计聚合 |
| `skill_catalog_mapping.py` | 数据库行到领域模型映射与内容哈希 |
| `db_skill_repository.py` | 基于数据库的统一技能仓储(实现 ISkillRepository, 供运行时 SkillService 使用) |
| `db_skill_usage_repository.py` | 技能使用记录Postgres仓储实现(C4效果回流) |
| `file_skill_repository.py` | SKILL.md frontmatter 解析与依赖门控辅助函数(供数据库仓储复用) |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；SQL 与事务在本层收口。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/skills/README.md](../README.md)

`skill_user_state.py` 安装、启用、收藏使用一次局部冲突更新。
