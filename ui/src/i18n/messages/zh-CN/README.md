# zh-CN 中文译文字典

`../en-US` 源字典的中文译文，键名与源字典一一对应，由 `satisfies Messages` 在类型检查阶段强制对齐。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `index.ts` | 汇总全部域译文字典并导出 `messages`（`satisfies Messages` 校验键集合） |
| `common.ts` / `errors.ts` / `nav.ts` / `ui.ts` | 通用词条、错误与请求文案、导航、通用组件文案 |
| `auth.ts` / `asset.ts` | 登录/注册/第三方/注销恢复；前台 asset 权限门控通用文案 |
| `chat.ts` / `chat-shell.ts` / `sessions.ts` / `tasks.ts` / `projects.ts` | 对话核心、会话外壳与工具/计划面板、会话列表、任务总览、项目 |
| `knowledge.ts` / `library.ts` / `skills.ts` / `automation.ts` / `bots.ts` / `services.ts` / `memory.ts` / `preview.ts` / `vnc.ts` / `organization.ts` | 各业务域页面与组件文案（organization 为组织控制台） |
| `settings.ts` / `lib.ts` | 设置窗口导航与面板文案；纯逻辑标签表 |
| `admin-users.ts` / `admin-identity.ts` / `admin-bots.ts` / `admin-models.ts` / `admin-system.ts` / `admin-integrations.ts` / `admin-skills.ts` / `admin-release.ts` | 管理端各视图文案（共用 `admin.*` 前缀；`admin-identity` 覆盖角色/权限/组织身份标签） |

## 约定

- 中文译文保持与 legacy 界面文案一致（含标点与全角括号），确保 `I18N_MODE=off` 关闭态与改造前逐字一致。
- 不在此目录存放注释、日志或用户内容；只放界面文案字典。
- 缺少键或有多余键会导致 `pnpm exec tsc --noEmit` 失败；中文字面量扫描由 `pnpm lint:i18n` 负责。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test src/i18n
pnpm lint:i18n
```
