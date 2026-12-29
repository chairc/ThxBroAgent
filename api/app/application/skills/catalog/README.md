# skills/catalog

技能目录写入与对话提炼能力子包

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
creation.py
draft.py
errors.py
limits.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `creation.py` | `SkillCreationMixin` | 技能写路径：创建（校验/归一化/归档恢复/配额新建）、编辑、包上传与对话保存 |
| `draft.py` | `SkillDraftMixin`、`_DraftInsufficientError` | 对话提炼：会话归属、回答定位、LLM 蒸馏、草稿归一化与降级模板 |
| `errors.py` | `SkillAccessError`、`SkillForbiddenError` | 技能访问异常叶子模块（经 `skills/service.py` 再导出） |
| `limits.py` | 长度/超时/控制字符常量 | 创建与提炼共享限制常量 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/skills/service.py`（`SkillCatalogService` 组合本子包 Mixin）

## 扩展指引

- 新增写路径/提炼辅助放本子包对应模块；共享限制与异常分别只放 `limits.py`、`errors.py`，不跨子包直接 import 私有实现。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
