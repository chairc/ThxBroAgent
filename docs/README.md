# ThxBro 通用智能体 — 项目文档

> **版本**: 2.0.0 | **更新日期**: 2026-11-25
> **文档标准**: 工业级交付

---

## 文档导航

本项目文档按角色与场景分为 6 份，覆盖架构、开发、部署、调试与结构参考：

| 序号 | 文档 | 角色 | 内容概要 |
|---|---|---|---|
| 01 | [架构总览](./01-architecture-overview.md) | 架构师 | 系统定位、整体架构、分层与业务域、Agent 执行模型、工具系统、执行面、服务拓扑、关键架构决策、安全设计 |
| 02 | [后端开发指南](./02-backend-development.md) | Python 工程师 | 技术栈、项目结构、分层规范、Agent/工具、提示词、配置、API/SSE 约定、迁移、技能中心、功能开关、测试、注释规范 |
| 03 | [前端开发指南](./03-frontend-development.md) | 前端工程师 | 技术栈、项目结构、页面与组件、API/SSO 认证、SSE 事件处理、状态管理、开发规范、部署形态 |
| 04 | [部署运维指南](./04-deployment-operations.md) | 运维工程师 | 部署架构、环境准备、一键部署、镜像构建、Nginx 模式、数据库/连接池/对象存储、监控、日常运维、备份恢复、升级回滚、故障排查、安全加固、Swarm |
| 05 | [本地调试指南](./05-local-debugging.md) | 全角色 | 后端/前端/沙箱环境准备、单测与断点、日志、独立脚本、集成调试、问题诊断流程、性能调试 |
| 06 | [项目结构参考](./06-project-structure.md) | 全角色 | 顶层结构、后端/前端/桌面端/容器/多模态模块结构、脚本与规格、命名约定、README 同步约定 |

---

## 快速入口

### 新人上手

1. 阅读 [01-架构总览](./01-architecture-overview.md) 理解系统全貌与业务域。
2. 阅读 [06-项目结构参考](./06-project-structure.md) 熟悉代码组织。
3. 按 [05-本地调试指南](./05-local-debugging.md) 搭建本地环境。

### 部署上线

1. 按 [04-部署运维指南](./04-deployment-operations.md) 执行 `./deploy.sh production`（Windows 用 `.\deploy.ps1`）。
2. 验证 `/api/status/live` 与前后端入口。
3. 参照 [部署配置指南](../部署配置指南.md) 完成 SSO、密钥、Nginx 与安全检查。
4. 首次部署执行 `scripts/bootstrap_admin.py` 初始化超级管理员。

### 开发贡献

- 后端：[02-后端开发指南](./02-backend-development.md)
- 前端：[03-前端开发指南](./03-frontend-development.md)
- 调试：[05-本地调试指南](./05-local-debugging.md)
- 改动前必读：[.specs/CONSTITUTION.md](../.specs/CONSTITUTION.md) 与 [.specs/README.md](../.specs/README.md)

---

## 技术栈速览

| 层 | 技术 |
|---|---|
| **后端** | Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) + Pydantic v2 |
| **前端** | Next.js 16.1.6 + React 19.2.3 + TypeScript + Tailwind CSS 4 + Radix UI |
| **桌面端** | Electron + Python 本地节点 sidecar（PyInstaller） |
| **沙箱** | Ubuntu 22.04 + Python 3.10 + Chromium + LibreOffice + VNC |
| **多模态** | Python 3.12 + Playwright + 多模态 LLM |
| **数据库** | PostgreSQL 15（pgvector）+ Redis 7.2.4 |
| **对象存储** | MinIO（默认）/ 腾讯 COS / 阿里 OSS |
| **编排** | Docker Compose（可选 Swarm） |
| **网关** | Nginx（一致性哈希 + SSE/WebSocket） |
| **LLM** | OpenAI 兼容协议（主 / 规划 / 快档 / 多模态四通道） |
| **协议** | MCP（Model Context Protocol）+ A2A（Agent-to-Agent） |
| **可观测性** | Prometheus + Grafana + node-exporter |

---

## 文档约定

- `docs/` 为参考文档目录，已被 `.gitignore` 排除；**新规格一律写到 `.specs/`**。
- 部署与配置的单一事实源为 [部署配置指南](../部署配置指南.md)；本文档中的命令与端口为运维速查，冲突时以实际脚本与指南为准。
- 代码与文档必须同步：新增/调整目录、接口、配置或流程后，更新对应文档与目录 README。
- 通用开发硬约束见 [.specs/CONSTITUTION.md](../.specs/CONSTITUTION.md)（优先级最高）。

---

## 相关文档

- [根 README](../README.md)：项目总览、完整配置清单与部署步骤
- [部署配置指南](../部署配置指南.md)：SSO、Nginx、生产环境与故障排查
- [api/README.md](../api/README.md)：后端接口、配置与本地开发
- [ui/README.md](../ui/README.md)：前端结构、API 地址与认证
- [docker/README.md](../docker/README.md)：容器编排与安装
- [desktop/README.md](../desktop/README.md)：桌面端运行链路与打包
- [.specs/README.md](../.specs/README.md)：Spec Coding 工作流
