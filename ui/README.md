# 前端 UI

基于 Next.js 的 Web 控制台，承载会话对话、项目管理、知识库、技能中心、定时任务、Bot/自动化、管理端与远程桌面（VNC）。

## 技术栈

- Next.js 16.1（App Router）+ React 19 + TypeScript
- Tailwind CSS 4 + Radix UI + lucide-react / sonner
- noVNC（远程桌面）、react-markdown + remark-gfm（消息渲染）
- docx-preview / pptx-preview / pdfjs-dist / xlsx（文件预览）
- Vitest + Testing Library（单元测试）

## 项目结构

```
ui/
├── src/
│   ├── app/                    # App Router 页面
│   │   ├── page.tsx            # 会话主页（对话 + 侧栏）
│   │   ├── layout.tsx          # 根布局（服务端注入 API 地址 + 动效首屏脚本）
│   │   ├── layout-client.tsx   # 路由守卫（登录态/管理员权限）
│   │   ├── template.tsx        # 路由切换入场动效容器
│   │   ├── login/              # SSO、手机号/邮箱登录与受配置控制的邮箱注册页
│   │   ├── callback/           # 统一回调（OIDC 换 JWT / 第三方登录与关联）
│   │   ├── sessions/           # 兼容路由，重定向到 /
│   │   ├── tasks/              # 任务账本
│   │   ├── knowledge/          # 知识库
│   │   ├── memory/             # 用户记忆
│   │   ├── skills/             # 技能中心
│   │   ├── bots/               # Bot 管理
│   │   ├── automation/         # 定时任务 / 自动化
│   │   ├── services/           # 用户服务配置
│   │   └── admin/              # 管理端（用户/权限/内容治理/版本发布）
│   ├── components/             # 按业务域分组：chat / sessions / projects / tasks /
│   │                           # knowledge / memory / skills / bots / automation /
│   │                           # services / admin / preview / vnc / ui / markdown / toggles
│   │                           # toggles/ 为主题三态、语言切换与界面动效开关（共用偏好控件）
│   │                           # markdown/ 为统一的 Markdown 渲染组件
│   ├── i18n/                   # 国际化运行时：字典、翻译/格式化纯函数、语言切换 Provider
│   │   ├── messages/en-US/     # 源语言字典（英文模板，类型基准）
│   │   ├── messages/zh-CN/     # 中文译文（satisfies Messages，缺键即类型错误）
│   │   ├── server.ts           # 服务端语言解析（Cookie → 默认语言 → 出厂值）
│   │   └── provider.tsx        # I18nProvider / useI18n（切换写 Cookie + 刷新路由）
│   ├── lib/                    # 纯逻辑按功能域分目录（详见 src/lib/README.md）
│   │   ├── api/                # API 客户端（fetch 封装、认证、类型）
│   │   ├── session/            # SSE 事件归一化、时间线、等待/完成/交付派生
│   │   ├── chat/               # 输入草稿、群协作成员状态
│   │   ├── files/              # 附件收集、预览类型、同步徽标
│   │   ├── local/              # 本地节点作用域、目录授权、沙箱路径、VNC 地址
│   │   ├── bots/               # Bot 版本配置表单、A2A 入站示例
│   │   ├── labels/             # 会话状态 / 任务类型标签词表
│   │   ├── ui/                 # 动效、主题过渡、快捷键、剪贴板、通知
│   │   ├── config/             # 构建期品牌配置
│   │   └── utils/              # cn()、相对时间与文件大小格式化（index.ts 即 @/lib/utils）
│   ├── hooks/                  # use-sessions / use-session-detail / use-task-ledger 等
│   ├── providers/              # 认证、会话、项目、主题、动效、应用设置 Provider
│   ├── config/app.config.ts    # 推荐问题、SSO 路由等静态配置
│   └── types/                  # noVNC 声明与 Web API 类型补充
├── public/                     # 静态资源
├── next.config.ts
├── vitest.config.ts            # 测试配置（jsdom + setup）
├── ecosystem.config.cjs        # PM2 启动模板（非容器部署用）
├── Dockerfile                  # 三阶段构建，输出 standalone
└── package.json
```

## API 地址与认证

前端不硬编码后端地址，按环境解析（见 `src/lib/api/fetch.ts`）：

| 环境 | `NEXT_PUBLIC_API_BASE_URL` 未设置时 | 说明 |
| --- | --- | --- |
| 开发（`next dev`） | `http://localhost:8000/api` | 本机兜底；跨机器/局域网访问时写 `ui/.env.local` 覆盖为实际地址 |
| 生产构建 | `/api` | 同源相对路径，经 Nginx 反代，内外网域名自动适配 |

常用环境变量：

| 变量 | 用途 |
| --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | 浏览器侧 API 根地址（Docker 构建默认 `/api`） |
| `INTERNAL_API_BASE_URL` | 服务端布局读取配置用的 API 地址（优先于 public） |
| `NEXT_PUBLIC_APP_NAME` / `NEXT_PUBLIC_APP_NICKNAME` | 品牌名与智能体昵称 |

认证流程：

1. 未登录访问受保护路由 → `/login`，从后端 `/auth/sso/config` 获取 IAM 授权地址；
2. IAM 登录后回调 `/callback?code=...`，前端调用 `/auth/sso/callback` 换取 JWT；
3. JWT 与 refresh token 存于 `localStorage`（`auth_token` / `auth_refresh_token`），请求自动附带 `Authorization: Bearer`；
4. 请求时上报当前 `Origin` 作为 `callback_uri`，由后端匹配内外网回调白名单。

第三方平台（GitHub / 微信）登录与关联同样复用 `/callback`：

1. 发起前先请求 `/auth/third-party/{code}/authorize?intent=login|bind` 拿授权地址，并把 `{code,intent}` 写入 `sessionStorage`（`third_party_pending`）；
2. 平台回调 `/callback?code=...&state=...` 后，页面按 `third_party_pending` 分流：有标记走 `/auth/third-party/{code}/callback`，无标记走 `/auth/sso/callback`；
3. 关联（bind）意图不替换当前会话，成功后回到 `/?settings=profile` 自动打开个人主页。

`/callback` 属于公开路径，且**已登录用户不再被踢回首页**：已登录用户发起关联时也要在本页完成 state 兑换，路由守卫仅在 `/login` 对已登录用户重定向。

聊天与任务事件通过 SSE 订阅（支持 `Last-Event-ID` 断连补发），VNC 通过 WebSocket 代理。

## 动效（Animate）

统一动效由 `src/lib/ui/motion.ts`、`src/providers/motion-provider.tsx`、`src/app/globals.css` 的 `.motion-*` 工具类组成：

- 开关入口：左侧头像菜单「外观设置」里的「界面动效」Switch，以及侧栏顶部/登录页主题下拉菜单中的同名开关。
- 偏好仅存本机 `localStorage`（`ui-motion-preference`）；未手动设置时默认「跟随系统」，系统开启「减少动态效果」时自动关闭，用户手动打开后覆盖系统。
- 生效时 `<html data-motion="on">`，关闭时 `data-motion="off"`：组件不追加动效类，且既有装饰动效（标题高光、会话标题跑马灯、折叠过渡）停止；加载转圈、进度条与 Radix 弹层开合属于功能性反馈，不受开关影响。
- 组件内用 `useMotion().enabled` 决定是否追加动效类；新增动效参数统一走 `globals.css` 的 `--motion-*` token，不写散落魔法值。

## 国际化（i18n）

- 源语言 `en-US`（字典模板），`zh-CN` 为译文；默认语言 `en-US`，可由管理端系统设置 `default_locale` 修改。
- 后端 `I18N_MODE` 缺省开启，语言切换入口出现在「外观设置」子菜单与登录页右上角；显式 `off` 时界面强制中文且不渲染入口。开启后按 Cookie `NEXT_LOCALE` →
  `default_locale` → `en-US` 决定语言，并在 `<html lang>` 同步。
- 已迁移范围：外壳/导航/登录、会话列表与对话区、任务总览、知识库、自动化、技能、文件预览、我的服务、Bot 群聊、我的记忆、VNC、通用 UI 组件、管理端全部页面与 `app/*` 页面。
- 组件用 `useI18n().t(key)`；`lib` 层用 `translate()`；请求头由 `lib/api/fetch.ts` 统一注入
  `X-Locale` / `Accept-Language`。目录与用法见 [src/i18n/README.md](src/i18n/README.md)。

## 本地开发

要求 Node.js ≥ 22、pnpm 9+（lockfile v9，npm 亦可）。

```bash
cd ui
pnpm install          # 或 npm install
pnpm dev              # http://localhost:3000
```

如需连本地后端：

```bash
# ui/.env.local
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
```

## 测试与构建

```bash
pnpm test             # vitest run
pnpm test:watch       # 监听模式
pnpm lint
pnpm build && pnpm start
```

## 部署

容器部署由仓库根目录的 `docker/` Compose 统一编排（生产覆盖文件提供 `ui` 服务，Nginx 反代 `/api`）：

```bash
# 仓库根目录执行
./deploy.sh production
```

Dockerfile 采用 `deps → builder → runner` 三阶段，基于 `node:22-alpine` + pnpm，构建参数 `NEXT_PUBLIC_API_BASE_URL=/api`，运行 `standalone/server.js`，以非 root 用户监听 3000。

非容器场景可用 PM2：

```bash
pnpm build
pm2 start ecosystem.config.cjs    # 默认应用名 web-app-ui，可用 PM2_APP_NAME 覆盖
```

## 相关文档

- [根 README](../README.md)：整体架构与部署
- [部署配置指南](../部署配置指南.md)：SSO、Nginx 与生产环境
- [api/README.md](../api/README.md)：接口与事件协议
- [docker/README.md](../docker/README.md)：容器编排与安装
