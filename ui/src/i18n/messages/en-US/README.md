# en-US 源语言字典

全项目界面文案的**源语言模板**（`MessageKey` 类型基准）。所有新增文案先写在本目录，再在 `../zh-CN` 补中文译文；源字典内不允许出现中文字符（由 `i18n/source.test.ts` 守护）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `index.ts` | 汇总全部域字典并导出 `messages`（类型基准） |
| `common.ts` / `errors.ts` / `nav.ts` / `ui.ts` | 通用词条、错误与请求文案、导航、通用组件文案 |
| `auth.ts` / `asset.ts` | 登录/注册/第三方/注销恢复；前台 asset 权限门控通用文案 |
| `chat.ts` / `chat-shell.ts` / `sessions.ts` / `tasks.ts` / `projects.ts` | 对话核心、会话外壳与工具/计划面板、会话列表、任务总览、项目 |
| `knowledge.ts` / `library.ts` / `skills.ts` / `automation.ts` / `bots.ts` / `services.ts` / `memory.ts` / `preview.ts` / `vnc.ts` / `organization.ts` | 各业务域页面与组件文案（资料库含文件库/编辑器/共享/配额/外链公开页；organization 为组织控制台） |
| `settings.ts` / `lib.ts` | 设置窗口导航与面板文案；纯逻辑标签表 |
| `admin-users.ts` / `admin-identity.ts` / `admin-bots.ts` / `admin-models.ts` / `admin-system.ts` / `admin-integrations.ts` / `admin-skills.ts` / `admin-release.ts` | 管理端各视图文案（共用 `admin.*` 前缀；`admin-identity` 覆盖角色/权限/组织身份标签） |

## 约定

- 键名统一 `域.组件.语义`，如 `nav.sessions.newSession`、`auth.password.submit`。
- 插值使用 `{name}` 占位符，占位符名称须与 `zh-CN` 一致；复数统一用 `{count}` 模板。
- 新增或调整域文件时同步修改 `index.ts` 与 `../README.md` 的域列表。
- `zh-CN` 用 `satisfies Messages` 校验键集合，缺键或多键在 `tsc --noEmit` 阶段报错。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test src/i18n
pnpm lint:i18n
```
