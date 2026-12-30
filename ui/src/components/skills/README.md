# 技能中心（components/skills）

用户端技能市场与技能详情/管理界面。

## 目录内容

| 文件 | 职责 |
|---|---|
| `skill-manager.tsx` | 技能列表、系统技能只读分区、技能详情（Markdown 说明）与安装/卸载交互；持有状态、请求与分页，弹窗委派给 `skill-manager-dialogs.tsx`；按 `asset.skill.read/write` 三态门控（无读码不请求并提示，无写码隐藏上传/新建/安装/收藏/编辑/删除/审核/回滚入口并提示只读） |
| `skill-manager-dialogs.tsx` | 技能详情/表单/上传/确认（删除与公开审核）弹窗集合，以及审核提示文案映射纯函数 `resolveReviewHintKey` |
| `skill-manager.test.tsx` | 门控断言：无读码不请求、只读隐藏写入口、读写展示写入口 |
| `skill-manager-dialogs.test.tsx` | 弹窗渲染、权限与禁用态、回调转发与审核提示映射断言 |
| `skill-icon.tsx` | 技能图标映射：名称关键词 → 语义 lucide 图标 + 稳定配色（`resolveSkillIcon` / `resolveSkillIconTone`） |

## 模块入口

- 页面级入口：`SkillManager`（`/skills` 页使用）。
- 图标映射同时被管理端 `components/admin/skill-management.tsx` 复用，新增关键词规则直接补在 `skill-icon.tsx`。

## 依赖边界

- 依赖：`@/lib/api/skill-center`、`components/ui/*`、`components/markdown/markdown-content`、`@/hooks/use-asset-permission`、`@/components/asset-permission-gate`、`@/i18n`。
- 不导入 `@/app`；管理端差异通过环境或接口字段区分，不复制本目录组件。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
```
