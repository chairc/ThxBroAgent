# 前端开发规范（`ui/`）

> 定位：[CONSTITUTION.md](./CONSTITUTION.md) §3"前端约束"的展开细则，工具无关（Cursor / Trae / Claude Code 一律以本文件为准）。
> 优先级：本文件 > 既有代码习惯 > 个人偏好。与 CONSTITUTION 冲突时以 CONSTITUTION 为准；与代码实际实现冲突时，先判定是规范过期还是代码偏离，再改对应一方，不得两边都留着。

***

## 1. 技术栈

| 项      | 选型                                  |
| ------ | ----------------------------------- |
| 框架     | Next.js 16.1.6（App Router）          |
| 语言     | TypeScript 5（`strict: true`）        |
| UI 运行时 | React 19.2.3                        |
| 样式     | Tailwind CSS 4                      |
| 组件库    | shadcn/ui（new-york style）+ Radix UI |
| 图标     | Lucide React                        |
| 测试     | Vitest + Testing Library            |

升级以上任一项属 L3，需先出规格并评审（见 CONSTITUTION C10 与 [README](./README.md) §4）。

## 2. 代码规范

### TypeScript

- 使用严格模式（`strict: true`）。
- 优先用 `type` 而非 `interface`（除非需要声明合并 / 扩展）。
- 组件 props 用 `Readonly<{}>` 或 `React.ComponentProps<"element">`。
- 禁止 `any`，必要时用 `unknown` 再收窄。
- 路径别名 `@/*` 指向 `./src/*`。

### React / Next.js

- 只用函数式组件与 Hooks。
- 服务端组件优先，仅在需要交互时加 `"use client"`。
- 组件文件用 PascalCase 或 kebab-case，与现有 `src/components/chat/*.tsx` 保持一致，不混用。
- 统一**命名导出**：`export { Component }`，不用 `default`。
- 遵循 App Router 约定（`page.tsx`、`layout.tsx`）。

### 组件开发

- UI 基础组件放 `@/components/ui/`，业务组件放 `@/components/`。
- 用 `cn()` 合并 Tailwind 类名。
- 用 `class-variance-authority`（CVA）定义组件变体。
- Radix UI 组件用 `asChild` 模式支持组合。
- 只用 shadcn 组件；缺失时先安装到 `@/components/ui/`，不自造基础组件。

### 样式规范

- 只用 Tailwind 工具类，配合 `cn(baseClasses, conditionalClasses)`。
- 颜色 / 间距走 `globals.css` 里的 CSS 变量，不写魔法值。
- 必须支持暗色模式（`dark:` 前缀）。

### 文件组织

| 类型     | 路径                                 |
| ------ | ---------------------------------- |
| 页面     | `src/app/**/page.tsx`              |
| 布局     | `src/app/**/layout.tsx`            |
| 组件     | `src/components/**/*.tsx`          |
| 工具函数   | `src/lib/**/*.ts`                  |
| Hooks  | `src/hooks/**/*.ts`                |
| 类型     | `src/types/**/*.ts`                |
| UI 设计稿 | `ui/docs/design/`（按需创建，按页面/模块分子目录） |

设计稿只提交轻量参考图（PNG/JPG）；Figma/Sketch/PSD 等大体积源文件通过在线链接引用。注意 `**/docs/` 被 `.gitignore` 屏蔽，确需入库时用 `git add -f`。开发组件时参照 `docs/design/` 还原 UI。

### 代码质量

- 遵循 ESLint（Next.js core-web-vitals + TypeScript）规则。
- 组件单一职责，保持简洁。
- 变量与函数名要有语义，必要时补类型注解。
- 不写复述代码的注释，代码应自解释。

### 导入顺序

1. React / Next.js 核心
2. 第三方库
3. 内部组件（`@/components`）
4. 工具函数与 Hooks（`@/lib`、`@/hooks`）
5. 类型定义
6. 样式文件

### 国际化（i18n）

- 源语言 `en-US`：字典模板与类型基准；`zh-CN` 为译文，`satisfies Messages` 保证键集合一致。
- 目录：`src/i18n/`（`config` / `types` / `translate` / `format` / `client` / `server` / `provider`），字典按域拆分在 `src/i18n/messages/{en-US,zh-CN}/`。
- 用法：组件内 `const { t } = useI18n()`；纯逻辑用 `translate(resolveClientLocale(), key, params)`；日期/数字/时长走 `i18n/format.ts` 的 `Intl` 封装。
- 键命名 `域.组件.语义`（如 `nav.sessions.newSession`）；占位符 `{name}` 中英同名；复数统一 `{count}` 模板。
- 新增文案：先写 `en-US` 英文源，再补 `zh-CN` 逐字中文；缺键或多键会在 `tsc` 阶段失败。
- 语言派生：`i18n_enabled=false` → 强制 `zh-CN`；否则 Cookie `NEXT_LOCALE` → `/app-config/ui.default_locale` → `en-US`。
- 请求语言由 `lib/api/fetch.ts` 统一注入 `X-Locale` / `Accept-Language`，组件内不拼 header。
- 不翻译：代码注释与日志、用户内容、Agent 产物、接口数据；禁止以文案文本做业务分支（错误分类看 `ApiError.code`）。
- 界面语言 ≠ Agent 回复语言：前端 locale（`NEXT_LOCALE`）只影响 UI 文案；Agent 回复跟随用户提问语言（后端 `REPLY_LANGUAGE_MODE`），前端不注入、不改写 Agent 内容。
- 门禁：`pnpm lint:i18n`（`ui/scripts/check-i18n.mjs`，零依赖）扫描中文残留，白名单须写理由；`pnpm test` 含 parity / source 一致性测试。

### 性能

- 依赖 Next.js 自动代码分割。
- 大组件用 `dynamic()` 动态导入。
- 图片用 `next/image`。
- 避免无必要的客户端组件。

## 3. 后端接口契约（前端消费视角）
- **Base URL**：`http://localhost:8000/api`
- **OpenAPI**：`http://localhost:8000/openapi.json`
- **统一响应体**：`{ code: number, msg: string, data: T | null }`

> 以下接口表是**前端已消费接口的快照**，不追求穷举。接口的权威来源是 `api/app/interfaces/` 的路由实现与 `/openapi.json`；两者与本节不一致时，以代码为准并同步修正本节。
> 任何接口 / SSE 事件的增删改受 CONSTITUTION C2 约束：只增不改，新增字段必须可选且有默认值，前端解析必须降级。

### 状态模块

| 方法  | 路径        | 说明                                 |
| --- | --------- | ---------------------------------- |
| GET | `/status` | 系统健康检查（postgres / redis / fastapi） |

### 设置模块

| 方法   | 路径                                              | 说明            |
| ---- | ----------------------------------------------- | ------------- |
| GET  | `/app-config/llm`                               | 获取 LLM 配置     |
| POST | `/app-config/llm`                               | 更新 LLM 配置     |
| GET  | `/app-config/agent`                             | 获取 Agent 通用配置 |
| POST | `/app-config/agent`                             | 更新 Agent 通用配置 |
| GET  | `/app-config/mcp-servers`                       | 获取 MCP 服务器列表  |
| POST | `/app-config/mcp-servers`                       | 新增 MCP 服务配置   |
| POST | `/app-config/mcp-servers/{server_name}/delete`  | 删除 MCP 服务     |
| POST | `/app-config/mcp-servers/{server_name}/enabled` | 更新 MCP 启用状态   |
| GET  | `/app-config/a2a-servers`                       | 获取 A2A 服务器列表  |
| POST | `/app-config/a2a-servers`                       | 新增 A2A 服务器    |
| POST | `/app-config/a2a-servers/{a2a_id}/delete`       | 删除 A2A 服务     |
| POST | `/app-config/a2a-servers/{a2a_id}/enabled`      | 更新 A2A 启用状态   |

### 用户与组织（组织 / RBAC / 订阅计划）

> 均需超级管理员；组织与 RBAC 接口受 `GET /app-config/features.org_rbac` 门控，计划接口受 `subscription_plan` 门控；开关关闭时接口返回 404。

| 方法   | 路径                                                    | 说明                       |
| ---- | ----------------------------------------------------- | ------------------------ |
| GET  | `/admin/organizations`                                | 组织列表（分页 + 关键词 + 状态）      |
| POST | `/admin/organizations`                                | 新建组织（自动加入属主并授予 owner）    |
| PUT  | `/admin/organizations/{org_id}`                       | 改名 / 归档 / 转移属主           |
| GET  | `/admin/organizations/{org_id}/members`               | 成员列表（含组织内角色）             |
| POST | `/admin/organizations/{org_id}/members`               | 添加成员并授予组织内角色             |
| DELETE | `/admin/organizations/{org_id}/members/{user_id}`   | 移除成员（同时撤销组织内角色）         |
| GET  | `/admin/permissions`                                  | 权限码目录（只读，按分类分组）          |
| GET  | `/admin/roles?org_id=`                                | 角色列表（空 org_id 返回系统模板）    |
| POST | `/admin/roles`                                        | 新建组织自定义角色                |
| PUT  | `/admin/roles/{role_id}`                              | 更新角色（权限码全量覆盖；系统角色只读）    |
| DELETE | `/admin/roles/{role_id}`                            | 删除组织角色（占用中 409）          |
| PUT  | `/admin/users/{user_id}/roles`                        | 覆盖用户在指定作用域内的角色授予        |
| GET  | `/admin/users/{user_id}/effective-access?org_id=`     | 有效权限 + 有效权益（只读预览，不参与鉴权） |
| GET  | `/admin/plans`                                        | 计划列表 + 权益矩阵              |
| PUT  | `/admin/plans/{plan_key}`                             | 更新计划与权益（值必须是标量）         |
| PUT  | `/admin/users/{user_id}/subscription`                 | 分配用户订阅                   |
| PUT  | `/admin/organizations/{org_id}/subscription`          | 分配组织订阅（解析时优先于用户订阅）      |

### 文件模块

| 方法   | 路径                          | 说明                        |
| ---- | --------------------------- | ------------------------- |
| POST | `/files`                    | 上传文件（multipart/form-data） |
| GET  | `/files/{file_id}`          | 获取文件信息                    |
| GET  | `/files/{file_id}/download` | 下载文件                      |

### 会话模块

| 方法   | 路径                                                  | 说明            |
| ---- | --------------------------------------------------- | ------------- |
| GET  | `/sessions`                                         | 获取会话列表        |
| POST | `/sessions`                                         | 创建新会话         |
| POST | `/sessions/stream`                                  | 流式获取会话列表（SSE） |
| GET  | `/sessions/{session_id}`                            | 获取会话详情        |
| POST | `/sessions/{session_id}/chat`                       | 发起聊天请求（SSE）   |
| POST | `/sessions/{session_id}/stop`                       | 停止会话          |
| POST | `/sessions/{session_id}/delete`                     | 删除会话          |
| POST | `/sessions/{session_id}/clear-unread-message-count` | 清除未读消息数       |
| GET  | `/sessions/{session_id}/files`                      | 获取会话文件列表      |
| POST | `/sessions/{session_id}/file`                       | 查看沙箱文件内容      |
| POST | `/sessions/{session_id}/shell`                      | 查看 Shell 输出   |

### SSE 事件类型

聊天接口（`POST /sessions/{session_id}/chat`）返回以下事件：

| 事件        | 说明                                         |
| --------- | ------------------------------------------ |
| `message` | 消息事件（含 role / message / attachments）       |
| `title`   | 会话标题更新                                     |
| `plan`    | 计划事件（含 steps 列表）                           |
| `step`    | 步骤事件（含 id / status / description）          |
| `tool`    | 工具调用事件（含 name / function / args / content） |
| `wait`    | 等待用户输入                                     |
| `done`    | 流结束                                        |
| `error`   | 错误事件                                       |

解析入口集中在 `@/lib/api/*` 与 `@/lib/session/session-events.ts`，组件内不得直接拼 URL 或自行解析 SSE。

### 关键枚举值

- **SessionStatus**：`pending` | `running` | `waiting` | `completed`
- **ExecutionStatus**：`pending` | `running` | `completed` | `failed`
- **ToolEventStatus**：`calling` | `called`
- **MCPTransport**：`stdio` | `sse` | `streamable_http`

## 4. 验证命令

```bash
# 在 ui/ 下
pnpm test                 # vitest run
pnpm exec tsc --noEmit    # 类型检查
pnpm lint
pnpm build                # 涉及构建配置或路由时必跑
```
