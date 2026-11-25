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
│   │   ├── layout.tsx          # 根布局（服务端注入 API 地址）
│   │   ├── layout-client.tsx   # 路由守卫（登录态/管理员权限）
│   │   ├── login/              # SSO 登录页
│   │   ├── callback/           # SSO 回调（code 换 JWT）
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
│   │                           # services / admin / preview / vnc / ui
│   ├── lib/
│   │   ├── api/                # API 客户端（fetch 封装、认证、类型）
│   │   └── *.ts                # 会话事件、文件预览、VNC URL、任务状态等纯逻辑
│   ├── hooks/                  # use-sessions / use-session-detail / use-task-ledger 等
│   ├── providers/              # 认证、会话、项目、主题、应用设置 Provider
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

聊天与任务事件通过 SSE 订阅（支持 `Last-Event-ID` 断连补发），VNC 通过 WebSocket 代理。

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
