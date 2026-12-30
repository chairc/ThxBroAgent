# bootstrap/wiring

按业务域拆分的依赖工厂：把基础设施实现装配到应用服务与端口上，单例语义保持不变。

## 目录结构

```text
wiring/
├── __init__.py  # 包入口
├── a2a.py  # A2A 入站协议服务装配。
├── admin.py  # 管理端服务装配（用户/组织/角色权限/订阅计划/MCP/A2A/用量）与第三方登录平台配置工厂。
├── agents.py  # Agent 执行面装配：LLM/搜索/缓存/沙箱池/分布式锁/TTL 与 AgentService 单例。
├── automation.py  # 自动化域装配：任务执行器/调度器/MCP 事件订阅/语义过滤/例程服务。
├── bots.py  # Bot 域装配：注册表/管理面/运行时/群聊编排。
├── config.py  # 应用配置与文件配置仓库的装配（config.yaml + DB 覆盖）。
├── drive.py  # 文件库域服务装配。
├── files.py  # 文件服务与文件同步后台 Worker 的装配。
├── organization.py  # 组织控制台服务装配。
├── identity.py  # 身份域装配：用户、OIDC、第三方登录、注册挑战与用户偏好服务。
├── knowledge.py  # 知识库域服务装配（含可选向量检索）。
├── memory.py  # 用户长期记忆域服务装配。
├── models.py  # 模型目录/用量服务装配（平台开关/个人模型上限注入）+ 健康巡检循环。
├── projects.py  # 项目域服务装配。
├── queue.py  # 同会话排队执行服务装配（开关关闭时零副作用）。
├── resources.py  # 接口层运行期资源装配：UoW 工厂、Redis、会话 Pub/Sub 池、本地节点桥、任务回调管理器。
├── runtime.py  # 运行期能力注册：把基础设施实现注册到应用层端口，并提供运行期配置来源读取。
├── sessions.py  # 会话域装配：会话服务、任务账本、唤醒、Worker 派生、分叉。
├── skills.py  # 技能服务与技能中心服务的装配（数据库为唯一事实来源）。
├── status.py  # 存活/健康状态服务装配。
├── subscription.py  # 订阅与积分服务装配（积分额度服务、注册赠送/周期授予服务）。
└── user_services.py  # 用户自建 MCP/A2A 服务配置装配。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a.py` | A2A 入站协议服务装配。 |
| `admin.py` | 管理端服务装配（用户/组织/角色权限/订阅计划/MCP/A2A/用量）与第三方登录平台配置（`get_identity_provider_admin_service`）。 |
| `agents.py` | Agent 执行面装配：LLM/搜索/缓存/沙箱池/分布式锁/TTL 与 AgentService 单例；无官方部署模型时降级构建（主对话走每轮个人模型解析，搜索栈回落 SearXNG），官方模型就绪后自动重建单例恢复部署级档位。 |
| `automation.py` | 自动化域装配：任务执行器/调度器/MCP 事件订阅/语义过滤/例程服务；执行器经提供者惰性解析 AgentService，未配置模型时列表/调度仍可用。 |
| `bots.py` | Bot 域装配：注册表/管理面/运行时/群聊编排。 |
| `config.py` | 应用配置与文件配置仓库的装配（config.yaml + DB 覆盖）。 |
| `drive.py` | 文件库域服务装配。 |
| `files.py` | 文件服务与文件同步后台 Worker 的装配。 |
| `organization.py` | 组织控制台服务装配（复用组织/访问子服务）。 |
| `identity.py` | 身份域装配：用户、OIDC、第三方登录、注册挑战、用户偏好（助理风格设置）与权限快照解析服务。 |
| `knowledge.py` | 知识库域服务装配（含可选向量检索与资料库配额联动）。 |
| `memory.py` | 用户长期记忆域服务装配。 |
| `models.py` | 模型目录与用量服务装配（私网 Base URL 开关、个人模型上限）；从目录解析部署级模型（主/规划/轻快/视觉兜底，30s 缓存；轻快档未配置时由主模型派生并关闭思考）与轻量档位链；持有 15 分钟健康巡检循环（Redis `SET NX` 多副本去重）。 |
| `projects.py` | 项目域服务装配。 |
| `queue.py` | 同会话排队执行服务装配（开关关闭时零副作用）。 |
| `resources.py` | 接口层运行期资源装配：`get_uow`、`get_redis`、会话 Pub/Sub 池、本地节点桥与任务回调管理器，供 `interfaces` 通过组合根入口获取基础设施能力。 |
| `runtime.py` | 运行期能力注册：把基础设施实现（含 Redis/UoW）注册到应用层与核心层共享端口，并读取 `config.yaml` / `experiments.yaml` / 环境变量为领域侧提供运行期配置原始来源。 |
| `sessions.py` | 会话域装配：会话服务、任务账本、唤醒、Worker 派生、分叉。 |
| `skills.py` | 技能服务与技能中心服务的装配（数据库为唯一事实来源）。 |
| `status.py` | 存活/健康状态服务装配。 |
| `subscription.py` | 订阅与积分服务装配：`get_credit_service`（额度链、预检、扣减、汇总、定价）与 `get_subscription_grant_service`（注册赠送、周期额度发放）。 |
| `user_services.py` | 用户自建 MCP/A2A 服务配置装配。 |

## 依赖与边界

- 可依赖全部业务层与基础设施层完成装配；不得包含业务规则。
- 业务代码不得反向 import `bootstrap`（独立脚本启动装配除外）。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[bootstrap/README.md](../README.md)

`identity.py` 为到期清理注入 Redis 文件编号索引，与会话删除使用相同键。
