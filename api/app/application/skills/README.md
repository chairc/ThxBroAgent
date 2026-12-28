# skills

技能目录、Skill 包管理与提示词注入

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
skill_catalog_creation.py
skill_catalog_draft.py
skill_catalog_errors.py
skill_catalog_limits.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `SkillAccessError`、`SkillForbiddenError`、`SkillCatalogService` | 技能中心应用服务门面 - 列表/详情/版本/安装/收藏/归档/审核/索引与指南 |
| `skill_catalog_creation.py` | `SkillCreationMixin` | 技能写路径：创建（校验/归一化/归档恢复/配额新建）、编辑、包上传与对话保存 |
| `skill_catalog_draft.py` | `SkillDraftMixin`、`_DraftInsufficientError` | 对话提炼：会话归属、回答定位、LLM 蒸馏、草稿归一化与降级模板 |
| `skill_catalog_errors.py` | `SkillAccessError`、`SkillForbiddenError` | 技能访问异常叶子模块（服务门面再导出） |
| `skill_catalog_limits.py` | 长度/超时/控制字符常量 | 创建与提炼共享限制常量 |

> 语言：`REPLY_LANGUAGE_MODE` 开启时，对话提炼技能的提示词按问答语言选择 `SKILL_EXTRACTION_PROMPT_ZH` / `_EN` 并追加 `<working_language>` 块，技能名称/描述跟随用户语言；关闭时固定中文模板、原样不变。

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/context/tools.py`、`app/application/agents/task/factory.py`、`app/application/memory/extraction/service.py`、`app/bootstrap/wiring/skills.py`、`app/domain/agents/tools/skill_authoring.py`、`app/interfaces/http/admin/admin_skill_routes.py`、`app/interfaces/http/skills/skill_catalog_routes.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；创建/编辑/上传/保存写路径放 `skill_catalog_creation.py`，对话提炼放 `skill_catalog_draft.py`，共享限制放 `skill_catalog_limits.py`；请求/响应模型放 `models.py`；不新建平行服务。
- 创建个人技能（手动创建、技能包保存、草稿保存）按 `owner_user_id + name` 判重；命中同名归档记录时恢复该记录并追加版本，不新建行——归档仍占用数据库唯一约束，不能当作"名称已释放"。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`service.py` 回滚同步关键词和扩展名，保留显式空列表。
