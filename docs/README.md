# ThxBro 项目文档

> 角色化技术文档入口。项目概览与快速开始见 [根 README](../README.md)；部署与配置的单一事实源见 [部署配置指南](../部署配置指南.md)。

---

## 文档地图

| 序号 | 文档 | 读者 | 解决的问题 |
| --- | --- | --- | --- |
| 01 | [架构总览](./01-architecture-overview.md) | 架构师、新成员 | 系统定位、分层与业务域、Agent 执行模型、工具系统、服务拓扑、安全与扩展性 |
| 02 | [后端开发指南](./02-backend-development.md) | Python 工程师 | 分层规范、Agent/工具开发、提示词、API/SSE 约定、权限路由与授权、迁移、技能中心、功能开关、测试 |
| 03 | [前端开发指南](./03-frontend-development.md) | 前端工程师 | 页面与组件、API 地址解析、SSO、权限门控、组织控制台、SSE 处理、状态管理、测试与构建 |
| 04 | [部署运维指南](./04-deployment-operations.md) | 运维工程师 | 部署架构、镜像构建、Nginx 模式、数据库与对象存储、监控、备份恢复、升级回滚、故障排查 |
| 05 | [本地调试指南](./05-local-debugging.md) | 全角色 | 后端/前端/沙箱环境、单测与断点、日志、集成调试、问题诊断、性能调试 |
| 06 | [项目结构参考](./06-project-structure.md) | 全角色 | 目录结构、命名约定、README 同步约定 |
| 07 | [权限框架指南](./07-permission-framework.md) | 后端、前端、权限维护者 | RBAC 双作用域模型、路由策略与执行链、授权审计、组织控制台、前端门控、扩展与排障 |

---

## 按场景阅读

### 第一次接触项目

1. [架构总览](./01-architecture-overview.md)：先建立"请求如何进入、Agent 如何执行、数据存在哪里"的整体认知。
2. [项目结构参考](./06-project-structure.md)：找到代码归属，避免把新代码放进错误目录。
3. [本地调试指南](./05-local-debugging.md)：把后端、前端、沙箱跑起来。

### 部署上线

1. [根 README](../README.md#快速开始)：完成最短可运行路径。
2. [部署配置指南](../部署配置指南.md)：逐项完成环境变量、SSO、Nginx、监控与上线检查清单。
3. [部署运维指南](./04-deployment-operations.md)：日常运维、备份恢复、升级回滚与故障排查。

### 开发功能

1. 先读 [.specs/CONSTITUTION.md](../.specs/CONSTITUTION.md) 与 [.specs/README.md](../.specs/README.md)，确认变更分级（L0–L3）。
2. 后端改 [02-后端开发指南](./02-backend-development.md)，前端改 [03-前端开发指南](./03-frontend-development.md)。
3. 涉及权限码、路由策略或页面门控时，先读 [07-权限框架指南](./07-permission-framework.md)。
4. 跨层或改接口/SSE 事件时，先写 `.specs/features/YYYYMM-<slug>/spec.md` 与 `tasks.md`。

### 排查问题

- 本地问题：[05-本地调试指南](./05-local-debugging.md)
- 线上问题：[04-部署运维指南](./04-deployment-operations.md) 与 [部署配置指南](../部署配置指南.md#12-故障排查)

---

## 文档与代码的边界

| 内容 | 应写在哪里 |
| --- | --- |
| 项目介绍、快速开始、能力清单 | 根 [README.md](../README.md) |
| 部署步骤、环境变量、配置项、SSO、Nginx、运维、FAQ | [部署配置指南.md](../部署配置指南.md) |
| 架构、开发规范、调试方法、目录结构、权限框架 | `docs/` 角色文档与权限专题 |
| 新功能规格、任务拆分、偏差记录 | `.specs/features/`（本地工作产物，不入库） |
| 长期开发约束与工作流 | `.specs/CONSTITUTION.md`、`.specs/README.md` |
| 各目录的局部说明 | 对应目录的 `README.md` |

约定：

- 部署与配置以 [部署配置指南](../部署配置指南.md) 为准；`docs/04` 中的命令为运维速查，冲突时以指南与脚本实际行为为准。
- 代码与文档同步：新增/调整目录、接口、配置或流程后，更新对应文档与目录 `README.md`。
- 文档内命令默认在仓库根目录执行；生产命令需带根 `.env` 与双 compose 文件前缀。

---

## 技术栈速览

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2.0 (async)、Pydantic v2、Alembic |
| 前端 | Next.js 16、React 19、TypeScript、Tailwind CSS 4、Radix UI |
| 桌面端 | Electron 33 + Python sidecar（PyInstaller） |
| 数据库 | PostgreSQL 15（pgvector）+ PgBouncer |
| 缓存/队列 | Redis 7.2（缓存、Stream、Pub/Sub、锁、分布式信号量） |
| 对象存储 | MinIO（默认）/ 腾讯 COS / 阿里 OSS |
| 网关 | Nginx（一致性哈希、SSE、WebSocket、限流、SSL） |
| 沙箱 | Ubuntu 22.04 + Chromium + LibreOffice + VNC |
| LLM | 多厂商（OpenAI 兼容 / Anthropic / Gemini），数据库模型目录：问答主模型 + 分类/规划/视觉角色 |
| 协议 | MCP（streamable-http）+ A2A |
| 可观测性 | Prometheus + Grafana + node-exporter |

---

## 相关入口

- [根 README](../README.md)：项目概览与快速开始
- [部署配置指南](../部署配置指南.md)：部署、配置与运维单一事实源
- [api/README.md](../api/README.md)：后端接口、分层结构与本地开发
- [ui/README.md](../ui/README.md)：前端结构、API 地址与认证
- [docker/README.md](../docker/README.md)：容器编排与安装
- [desktop/README.md](../desktop/README.md)：桌面端运行链路与打包
- [mcp-multimodal/readme.md](../mcp-multimodal/readme.md)：多模态 MCP 服务
- [.specs/README.md](../.specs/README.md)：Spec Coding 工作流与模板
