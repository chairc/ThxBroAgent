# 字典（messages）

按业务域拆分的双语字典：

- `en-US/`：**源语言模板**，同时定义 `MessageKey` 类型基准（`index.ts` 汇总导出 `messages`）。
- `zh-CN/`：译文，`index.ts` 使用 `satisfies Messages` 校验键集合；缺键或多键都会让 `tsc` 失败。

## 命名与拆分

- 键名统一 `域.组件.语义`，如 `nav.sessions.newSession`、`auth.password.submit`。
- 同一域的文案放同域文件，当前域文件：
  - 通用：`common` / `asset`（前台 asset 权限门控通用文案） / `errors` / `nav` / `auth`（含登录、邮箱注册与验证码状态、第三方首登补验证、账号恢复页） / `ui`
  - 会话与项目：`sessions` / `projects` / `chat`（对话核心）/ `chat-shell`（会话外壳、工具与计划面板）/ `tasks`
  - 业务域：`knowledge` / `library`（资料库：文件库、编辑器、共享、配额、外链公开页） / `automation` / `skills` / `preview` / `services` / `bots` / `memory` / `vnc` / `organization`（组织控制台）
  - 设置窗口：`settings`（左下角头像菜单入口的导航、分组与各面板文案）
  - 管理端：`admin-users`（含手动创建用户与待注销账户） / `admin-bots` / `admin-models`（模型供应商与用量报表） / `admin-system` / `admin-integrations` / `admin-skills` / `admin-release`（共用 `admin.*` 前缀）
  - 纯逻辑标签表：`lib`
- `chat` 与 `chat-shell` 共用 `chat.*` 前缀，拆分只为降低并行维护冲突。
- 插值使用 `{name}` 占位符，两种语言的占位符名称必须一致；复数统一用 `{count}` 模板。
- 中文译文**逐字复制**现有界面文案（含标点与全角括号），保证关闭态（legacy 中文）与改造前一致。
- 源字典内不允许出现中文字符，由 `i18n/source.test.ts` 守护。

## 新增语言

新增语言 = 新增 `messages/<locale>/` 目录 + 在 `i18n/config.ts` 的 `SUPPORTED_LOCALES` 登记，
不改组件与业务代码；语言模板永远是英文。
