# 技能领域包（`app/domain/skills`）

技能（Skills）的领域实现：技能加载与匹配、SKILL.md 包解析与规范校验、沙箱脚本同步、提示词缓存，以及技能中心读模型与仓储端口。位于 `api/app/domain/` 下，仓储实现位于 `infrastructure/persistence/skills/`，用例编排位于 `application/skills/`。

## 目录结构

```
skills/
├── services/        # 领域服务：技能查询匹配、脚本同步
├── authoring/       # 技能包创作：SKILL.md 解析组装、规范校验
├── cache/           # 缓存：技能索引提示词
├── models/          # 领域模型：技能、技能中心读模型、使用记录
└── repositories/    # 仓储协议：技能、技能中心、使用记录
```

## 模块职责

### services

| 模块 | 职责 |
| --- | --- |
| `skill_service.py` | `SkillService`：技能查询、匹配、可见性过滤与提示词生成；`SkillMatcher`、`SkillContextTracker` 辅助匹配与会话上下文 |
| `script_sync.py` | 技能脚本 → 沙箱增量同步：manifest（路径 → md5）比对，仅上传新增/变更文件；任务路径与预热池共用 |

### authoring

| 模块 | 职责 |
| --- | --- |
| `package_parser.py` | 解析 SKILL.md frontmatter 与正文、组装完整文档、资源路径安全校验、生成前端预览结果 |
| `spec_validator.py` | SKILL.md 规范校验：`name` / `description` 形态与长度，告警不阻断 |

### cache

| 模块 | 职责 |
| --- | --- |
| `prompt_cache.py` | `SkillsPromptCache`：启动时预生成技能索引提示词（中英两版），运行时按会话注入；`get_prompt(session_id, language)` 选择基础索引与“最近使用”块；支持跨副本指纹感知与异步重建 |

### models

| 模块 | 职责 |
| --- | --- |
| `skill.py` | 技能核心结构：`Skill`、`SkillMetadata`、`SkillRequires`、`SkillDependency` |
| `skill_catalog.py` | 技能中心读模型：`SkillRecord`、`SkillVersion`、`SkillAsset`、`SkillUserState`、`SkillStats`、`SkillPackageParseResult` 等 |
| `skill_usage.py` | 技能使用记录模型（效果回流） |

### repositories

| 模块 | 职责 |
| --- | --- |
| `skill_repository.py` | 技能持久化端口 `ISkillRepository` |
| `skill_catalog_repository.py` | 技能中心持久化端口 `SkillCatalogRepository` |
| `skill_usage_repository.py` | 技能使用记录端口 `ISkillUsageRepository` 与统计结构 |

## 关键链路

```
技能加载与注入
  启动：bootstrap/lifecycle → cache/prompt_cache.SkillsPromptCache
        ← services/skill_service.SkillService.generate_skills_prompt
  运行：planner_react_flow → SkillsPromptCache.get_prompt（按会话注入最近使用技能）
        → tools/skill.SkillTool（Agent 主动查询技能指南）

技能上传 / 迁移
  application/skills/skill_catalog_service
    → authoring/package_parser（解析、组装、资源安全校验）
    → authoring/spec_validator（SKILL.md 规范校验）
    → repositories/*（持久化）

脚本下发沙箱
  runtime/sandbox_bootstrap、runtime/agent_task_runner
    → services/script_sync.sync_skill_scripts
    → skill_assets（数据库，经 SkillService.read_asset 读取）或文件仓库回退
    → manifest 比对后增量上传
```

## 命名与分层约定

- 包目录使用小写职能名：`services`、`authoring`、`cache`、`models`、`repositories`。
- 模块统一 `snake_case`，取消私有 `_` 前缀，仅保留 `__init__.py`。
- 按角色使用稳定后缀：`*_service`（领域服务）、`*_sync`（同步）、`*_parser`（解析组装）、`*_validator`（规范校验）、`*_cache`（缓存）、`*_repository`（仓储端口）。
- 全部使用绝对导入（`app.domain.skills.<子包>.<模块>`）。
- `repositories/` 只定义协议，实现放在 `infrastructure/persistence/skills/`；领域层不得直连数据库。
- 安全红线保持：上传仅保存与审核、不执行脚本；只允许文本类脚本/模板/参考资料，二进制与可执行文件拒绝。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增技能查询、匹配或提示词逻辑 | `services/skill_service.py` |
| 新增沙箱脚本同步策略 | `services/script_sync.py` |
| 新增 SKILL.md 解析、组装或资源校验 | `authoring/package_parser.py` |
| 新增 SKILL.md 规范约束 | `authoring/spec_validator.py` |
| 新增技能提示词缓存能力 | `cache/prompt_cache.py` |
| 新增技能数据结构 | `models/skill.py` / `models/skill_catalog.py` |
| 新增持久化端口 | `repositories/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

移动或重命名模块后，建议额外做一次全包导入冒烟：

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.skills as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("skills import ok")
PY
```
