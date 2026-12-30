# 设置窗口（settings）

左下角头像菜单中的「设置」项打开的双栏设置窗口：左栏为可搜索的分组导航，右栏为选中项内容。

## 目录内容

| 文件 | 职责 |
|---|---|
| `settings-dialog.tsx` | 窗口外壳：Dialog 基座、搜索输入框（放大镜图标 + input）、分组导航、右栏面板挂载与关闭按钮；动效开启时导航逐项入场、条目按压反馈、切换面板以淡入上浮过渡（均由 `<html data-motion>` 门控） |
| `settings-nav.ts` | 左栏分组/条目配置（`SETTINGS_NAV_GROUPS`）、`SettingsSectionId` 类型与搜索过滤 `filterSettingsNav` |
| `panel-shell.tsx` | 各面板统一的标题/说明/内边距外壳 |
| `panel-general.tsx` | 功能（常规偏好）：界面动效开关 + 界面语言（i18n 关闭时不渲染语言行） |
| `panel-profile.tsx` | 个人主页：只读展示当前登录用户字段、第三方账号关联/解绑（受全局开关控制）、危险区「注销账号」入口（状态与请求在此，危险区视图委派给 `profile-account-deletion.tsx`），未登录给出登录入口 |
| `profile-account-deletion.tsx` | 号码注销危险区展示层：标题说明、待注销恢复面板、处置清单与验证表单，按 loading/error/empty/pending/ready 分发 |
| `panel-organizations.tsx` | 我的组织：列出已加入组织与组织角色，展示当前组织，支持切换；切换后权限上下文由 AuthProvider 刷新 |
| `panel-appearance.tsx` | 外观：主题三态（跟随系统 / 浅色 / 深色）与主题风格色卡（radio 组，方向键可切换）；明暗切换走 `@/hooks/use-theme-transition`，风格切换走 `@/hooks/use-theme-style`，动效开启时均以交叉淡化完成换肤 |
| `panel-shortcuts.tsx` | 快捷键：点击键位录制新组合（Esc 取消）、垃圾桶清除绑定、底部「恢复默认键位」；绑定来自 `@/lib/ui/shortcut-bindings` 并实时同步左侧面板 |
| `panel-chat-flow.tsx` | 对话流：显示文件修改过程（右侧操作面板自动展开）、运行中发送方式（排队 / 立即发送）、执行过程展示（简洁 / 详细）；偏好来自 `@/hooks/use-chat-flow-prefs`，切换即生效 |
| `panel-personalization.tsx` | 个性化：ThxBro 回复语气（默认/简洁/专业/温暖/幽默）+ 人设（不使用/通用助手/严谨工程师/耐心老师/灵感搭子/自定义 ≤500 字），显式保存与恢复默认；读写 `/user-settings/assistant-style`，取值归一化在 `@/lib/ui/assistant-style` |
| `panel-memory.tsx` | 我的记忆：复用 `MemoryManager` 的增删与项目筛选逻辑，标题/说明由 `panel-shell.tsx` 统一渲染 |
| `panel-custom-model.tsx` | 自定义模型：个人模型卡片列表（默认/停用/健康徽标、启停、编辑、星标收藏、设为默认、删除）+ 官方模型数量提示与只读列表（动效开启时淡入上浮、条目交错入场）；供应商预设与默认 token 常量复用 `lib/api/models`；编辑抽屉委派给 `panel-custom-model-editor.tsx` |
| `panel-custom-model-editor.tsx` | 自定义模型编辑抽屉：表单状态模型、`formFromModel` / `toPayload` / `validateForm` 纯逻辑与抽屉 UI（基本信息、接入、能力、高级参数、测试连接） |
| `panel-plan-summary.tsx` | 套餐积分概览区：套餐状态与有效期卡片、总额度进度条与刷新、额度来源与积分流水列表，含时间/积分格式化与来源名称映射 |
| `panel-plan.tsx` | 套餐积分：展示当前套餐状态、额度来源与剩余、有效期与积分流水，剩余额度卡片内提供手动刷新按钮（请求期间图标旋转并保留当前内容，最短 450ms 动效反馈后重新加载摘要与流水）；摘要 `plan_exempt=true`（超管/平台管理员）时展示套餐豁免徽标与说明且不显示阻断提示；升级套餐弹窗仅列更高档位公开计划并提交切换，充值积分弹窗输入数量即时入账，成功刷新数据并提示；入口默认展示，仅在 `CREDITS_USER_SUBSCRIPTION_ENABLED=off`（或 features 中显式关闭）时隐藏 |
| `panel-about.tsx` | 关于和获取帮助：应用名、开发者与官方仓库链接（地址取 `lib/config` 的 `REPOSITORY_URL`） |
| `settings-nav.test.ts` | 左栏分组、搜索过滤与条目映射断言 |
| `settings-dialog.test.tsx` | 设置窗口交互、导航与动效开关断言 |
| `panel-profile.test.tsx` | 个人主页与注销影响预览基线断言 |
| `profile-account-deletion.test.tsx` | 注销危险区各状态展示与恢复入口断言 |
| `panel-chat-flow.test.tsx` | 对话流偏好切换断言 |
| `panel-personalization.test.tsx` | 个性化语气/人设保存与恢复默认断言 |
| `panel-custom-model.test.tsx` | 自定义模型卡片与编辑抽屉断言 |
| `panel-plan.test.tsx` | 套餐积分面板断言：套餐状态/剩余/流水/阻断原因、刷新按钮、升级候选过滤与提交、充值提交刷新 |

## 模块入口

- 唯一对外入口：`SettingsDialog`（命名导出，受控 `open` / `onOpenChange` / `initialSection`），由 `components/sessions/left-panel.tsx` 左下角头像菜单中位于「系统设置」之上的「设置」项调用；第三方关联回调后左栏读取 `/?settings=profile` 自动定位个人主页；对话错误卡片通过 `app:open-settings` 事件（`detail.section = 'plan'`）直接打开套餐积分分区。`plan` 条目受 `useUiFeatures().credits_user_subscription` 门控，关闭时隐藏。
- 新增面板：在 `settings-nav.ts` 的 `SETTINGS_NAV_GROUPS` 登记条目，在 `settings-dialog.tsx` 的 `renderPanel` 补分支与面板组件。

## 依赖边界

- 依赖：`components/ui/*`（Dialog / Input / SegmentedControl / Switch / Avatar / Button / Kbd / Sheet / Select / Badge）、`@/i18n`、`@/providers`（auth / app-settings / motion）、`@/lib/ui/shortcuts`、`@/lib/ui/chat-flow-prefs`（经 `@/hooks/use-chat-flow-prefs` 订阅）。
- 不新增无关后端接口：面板数据优先来自既有 Provider 或既有 API 模块；个人主页额外读取 `/auth/login-methods`、`/auth/third-party/bindings`、解绑接口与 `/auth/account-deletion/impact`，失败时只影响对应区块。
- 自定义模型走 `modelApi`（`/app-config/my-models*`、`/app-config/chat-models`），密钥只写不读。
- 文案全部来自 `@/i18n` 的 `settings.*` 域，不在组件内写中文或英文用户可见文案。
- 未实现的条目用 `comingSoon: true` 标记（置灰 +「即将上线」徽标），不参与面板切换。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/settings        # 本目录单测（导航配置 + 窗口交互）
pnpm exec tsc --noEmit
pnpm lint:i18n
```
