# ============================================================================
# 前端 UI 生产镜像（Next.js standalone + pnpm）
# 构建参数：NEXT_PUBLIC_API_BASE_URL（默认 /api，由 Nginx 反代到后端）
# ============================================================================

# Stage 1: 安装依赖
FROM node:22-alpine AS deps
WORKDIR /app
# 内网环境走npmmirror(corepack拉取pnpm与依赖安装均经国内镜像)
# pnpm版本钉死(浮动latest会导致层缓存失配+binary重复下载, 构建不可复现)
# 镜像源可经 --build-arg 覆盖: npmmirror 个别包偶发 500 时可切 registry.npmjs.org
ARG COREPACK_REGISTRY=https://registry.npmmirror.com
ENV COREPACK_NPM_REGISTRY=$COREPACK_REGISTRY
RUN corepack enable && corepack prepare pnpm@12.14.0 --activate
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile --registry=$COREPACK_REGISTRY

# Stage 2: 构建应用
FROM node:22-alpine AS builder
WORKDIR /app
ARG COREPACK_REGISTRY=https://registry.npmmirror.com
ENV COREPACK_NPM_REGISTRY=$COREPACK_REGISTRY
RUN corepack enable && corepack prepare pnpm@12.14.0 --activate
COPY --from=deps /app/node_modules ./node_modules
COPY . .

ARG NEXT_PUBLIC_API_BASE_URL=/api
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
# 应用名称(全项目统一配置, 默认值与 api/desktop 保持一致)
ARG NEXT_PUBLIC_APP_NAME=ThxBro
ENV NEXT_PUBLIC_APP_NAME=$NEXT_PUBLIC_APP_NAME
# 智能体昵称(对话回复标题行, 默认值与 api 的 APP_NICKNAME 保持一致)
ARG NEXT_PUBLIC_APP_NICKNAME=ThxBro
ENV NEXT_PUBLIC_APP_NICKNAME=$NEXT_PUBLIC_APP_NICKNAME
ENV NEXT_TELEMETRY_DISABLED=1

RUN pnpm run build

# Stage 3: 生产运行（standalone 精简产物）
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["node", "server.js"]
