# 领域端口包（`app/domain/ports`）

跨层依赖倒置的协议与契约定义。`domain` 通过本包声明"需要什么能力"，`infrastructure` 提供实现，`bootstrap/wiring` 负责装配；端口本身不包含实现、不读配置、不建立连接。

## 目录结构

```
ports/
├── llm/          # LLM 调用、用量上报、响应解析
├── task/         # 任务执行、消息队列、回调、异步句柄、轮询统计
├── sandbox/      # 沙箱能力、执行环境、文件系统契约
├── storage/      # 对象存储、Unit of Work、缓存与注册表
├── search/       # 搜索/抓取、查询优化、结果缓存
├── integration/  # 浏览器、VNC、A2A 卡片缓存
├── agents/       # Agent 工具依赖的知识库/召回/技能/记忆能力
├── identity/     # 第三方登录平台适配器契约
├── notifications/ # 验证码存储与邮件/短信投递契约
├── security/      # 应用服务所需的密钥加解密协议
├── media/        # 图片压缩等媒体处理能力
├── health/       # 健康检查
└── runtime/      # 应用层运行期能力端口与共享缓存键
```

## 模块职责

### llm

| 模块 | 契约 |
| --- | --- |
| `llm.py` | `LLM` 协议与 `LLMStreamChunk` |
| `usage.py` | `LLMUsageStats`、`report_llm_usage`、`llm_usage_scope`、`with_ttft`、`extract_usage` |
| `dsml_parser.py` | DSML 工具调用标记解析：`parse_dsml_to_tool_calls`、`strip_dsml_artifacts`、`StreamingDSMLFilter` |
| `json_parser.py` | `JSONParser` 协议 |

### task

| 模块 | 契约 |
| --- | --- |
| `task.py` | `TaskRunner`（ABC）、`Task`（Protocol） |
| `change_bus.py` | `TaskChangeEvent`、`TaskChangeBus` |
| `message_queue.py` | `MessageQueue` 协议 |
| `callback.py` | `TaskCallbackManager`（ABC） |
| `async_handle_registry.py` | `IAsyncHandleRegistry` |
| `poll_stats.py` | `IPollStatsCollector` |

### sandbox

| 模块 | 契约 |
| --- | --- |
| `sandbox.py` | `Sandbox` 协议（命令执行、文件读写、环境声明） |
| `contract.py` | 沙箱文件系统契约常量与纯函数（交付路径、内部路径、上传路径、交付语义） |
| `execution_env.py` | `SandboxCapabilities` 与环境类型常量（`cloud_docker` / `local_node`） |

### storage

| 模块 | 契约 |
| --- | --- |
| `file_storage.py` | `FileStorage` 对象存储协议 |
| `uow.py` | `IUnitOfWork`：聚合会话、文件、技能、Bot、自动化、知识库、记忆、管理等全部领域仓储端口 |
| `tool_cache.py` | `IToolResultCache` 幂等工具结果缓存 |
| `session_prompt_cache.py` | `ISessionPromptCache` 会话提示词缓存 |
| `idempotent_tool_registry.py` | `IIdempotentToolRegistry` 幂等工具调用去重 |
| `context_spill_registry.py` | `ISessionSpillRegistry` 上下文溢出登记 |
| `authz_snapshot_cache.py` | `AuthzSnapshotCache` 按用户 + 授权版本 + 作用域 + 组织缓存有效权限码 |
| `quota.py` | 云空间配额与用量端口（跨域写入校验/累加） |

### search

| 模块 | 契约 |
| --- | --- |
| `search.py` | `SearchEngine`、`ContentFetcher` |
| `search_cache.py` | `ISearchCache` |
| `query_refiner.py` | `IQueryRefiner` |

### integration / health

| 模块 | 契约 |
| --- | --- |
| `integration/browser.py` | `Browser` 浏览器自动化协议 |
| `integration/vnc_status_tracker.py` | `IVNCStatusTracker` |
| `integration/a2a_card_cache.py` | `IA2ACardCache` |
| `agents/knowledge.py` | `KnowledgeRetriever` 知识库检索 |
| `agents/session_recall.py` | `SessionRecaller`、`SessionRecallHitView` 跨会话召回 |
| `agents/skill_catalog.py` | `SkillCatalog` 个人技能目录 |
| `agents/user_memory.py` | `UserMemoryStore`、`UserMemoryView` 用户长期记忆 |
| `identity/third_party.py` | `ThirdPartyAuthProvider` 第三方授权码登录适配器 |
| `media/image_compressor.py` | `IImageCompressor` 图片压缩 |
| `health/health_checker.py` | `HealthChecker` → `HealthStatus` |

### notifications / security / runtime

| 模块 | 契约 |
| --- | --- |
| `notifications/challenges.py` | `VerificationChallenge`、`VerificationChallengeStore`：一次性验证码的创建、冷却与原子消费 |
| `notifications/delivery.py` | `EmailSender` / `SmsSender` 协议、`EmailDeliveryConfig` 与归一化异常 `NotificationDeliveryError` |
| `security/secret_cipher.py` | `SecretCipher` 敏感值加解密协议 |
| `runtime/providers.py`、`runtime/cache_keys.py` | 应用层运行期能力端口与用户工具配置缓存共享键/TTL |

## 装配关系

```
application / domain 用例
  → 依赖 app.domain.ports.<子包>.<模块> 的协议
  → bootstrap/wiring/* 注入具体实现
  → infrastructure/{persistence,external,storage}/* 提供实现
```

`storage/uow.py` 是组合端口：它把各领域的 Repository 协议聚合成一个事务边界，具体实现在 `infrastructure/persistence/uow.py`。

## 命名与分层约定

- 包目录使用小写能力域：`llm`、`task`、`sandbox`、`storage`、`search`、`integration`、`agents`、`identity`、`notifications`、`security`、`media`、`health`、`runtime`。
- 模块统一 `snake_case`，取消目录内冗余前缀（`llm_usage` → `usage`、`task_change_bus` → `change_bus`、`task_callback` → `callback`、`sandbox_contract` → `contract`）。
- 端口只定义契约：
  - 纯抽象优先使用 `typing.Protocol`；
  - 需要共享实现或模板方法时使用 `ABC`（`TaskRunner`、`TaskCallbackManager`、`IUnitOfWork`）；
  - 与契约强相关的值对象/常量可留在同一模块（`LLMStreamChunk`、`SandboxCapabilities`、`TaskChangeEvent`）。
- 禁止在端口模块内做 IO、读配置、创建客户端或依赖基础设施层。
- 全部使用绝对导入（`app.domain.ports.<子包>.<模块>`）。
- 新增端口按能力归入既有子包；不新增包根顶层模块。

## 新增端口放置指引

| 需求 | 放置位置 |
| --- | --- |
| 模型调用、用量或响应解析 | `llm/` |
| 任务、队列、回调、异步句柄、轮询统计 | `task/` |
| 沙箱能力、执行环境、路径契约 | `sandbox/` |
| 对象存储、UoW、缓存与去重注册表 | `storage/` |
| 搜索、抓取、查询优化 | `search/` |
| 浏览器、VNC、A2A 等外部集成 | `integration/` |
| Agent 工具依赖的知识库/召回/技能/记忆能力 | `agents/` |
| 第三方登录平台授权码流程契约 | `identity/` |
| 验证码存储、邮件/短信投递契约 | `notifications/` |
| 密钥加解密能力契约 | `security/` |
| 图片压缩等媒体处理 | `media/` |
| 健康检查 | `health/` |
| 应用层运行期能力端口与缓存键 | `runtime/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.ports as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("ports import ok")
PY
```
