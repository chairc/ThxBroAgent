# 技能中心（components/skills）

用户端技能市场与技能详情/管理界面。

## 目录内容

| 文件 | 职责 |
|---|---|
| `skill-manager.tsx` | 技能列表、系统技能只读分区、技能详情（Markdown 说明）与安装/卸载交互 |
| `skill-icon.tsx` | 技能图标映射：名称关键词 → 语义 lucide 图标 + 稳定配色（`resolveSkillIcon` / `resolveSkillIconTone`） |

## 模块入口

- 页面级入口：`SkillManager`（`/skills` 页使用）。
- 图标映射同时被管理端 `components/admin/skill-management.tsx` 复用，新增关键词规则直接补在 `skill-icon.tsx`。

## 依赖边界

- 依赖：`@/lib/api/skill-center`、`components/ui/*`、`components/markdown/markdown-content`、`@/i18n`。
- 不导入 `@/app`；管理端差异通过环境或接口字段区分，不复制本目录组件。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
```
