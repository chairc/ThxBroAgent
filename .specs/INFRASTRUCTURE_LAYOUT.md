# 基础设施层目录规范（`app/infrastructure/`）

> 定位：`CONSTITUTION.md` 的后端基础设施层展开细则，约束 `api/app/infrastructure/` 的目录形态、适配器职责与依赖边界。
> 优先级：`CONSTITUTION.md` > 本文件 > `api/app/infrastructure/README.md`。
> 性质：架构约定与判据，不含具体业务实现。存量结构按 C10 最小改动渐进收敛，不因本文件单独发起大范围搬迁。

---

## 1. 定位与目标

`infrastructure/` 是 Clean Architecture / Ports and Adapters 中的**驱动端适配器层**：把领域层定义的仓储、外部能力和运行时端口接到 PostgreSQL、Redis、LLM SDK、浏览器、沙箱、对象存储等具体技术。

```text
interfaces → application → domain ← infrastructure
                    ↑                 ↑
                    └── bootstrap ────┘
```

- `domain/` 拥有领域模型、规则和端口（Protocol / ABC）。
- `infrastructure/` 实现端口，处理技术协议、序列化、连接、重试、超时与供应商差异。
- `bootstrap/wiring/` 负责跨适配器和应用服务的对象图装配；进程生命周期由 `bootstrap/lifecycle.py` 管理。
- `interfaces/` 负责入口协议转换，不直接构造或调用具体基础设施适配器。

基础设施层不承载用例编排、权限策略或领域规则，不拥有第二套业务模型，也不定义仅为 HTTP 响应服务的异常。

---

## 2. 当前基础目录与职责

```text
api/app/infrastructure/
├── connector/       # 桌面本地节点通信适配器
├── external/        # LLM、浏览器、沙箱、搜索、对象存储等外部能力适配器
├── logging/         # 日志后端初始化
├── observability/   # 运行时指标与资源水位采集适配器
├── persistence/     # SQLAlchemy ORM、仓储实现与数据库 UoW
├── security/        # 凭证加密等技术实现
├── storage/         # Redis/Postgres 客户端、缓存、协调原语与注册表
└── db_sanitize.py   # PostgreSQL 数据清洗实现
```

既有顶层职责保持稳定。新文件应归入现有职责之一；不能仅为目录对称新建空包。`external/file_storage/` 表示对象存储适配器；`storage/` 表示进程共享的数据库、缓存和协调基础设施，两者用途不同，不合并。

### 2.1 持久化适配器

```text
persistence/
├── base.py
├── models_registry.py
├── uow.py
└── <业务域>/
    ├── models/
    └── repositories/
```

- ORM 模型仅描述数据库结构，放在 `persistence/<业务域>/models/`；领域模型仍放在 `domain/`。
- Repository 实现放在相应业务域的 `repositories/`，实现 `domain` 定义的仓储端口，并负责 ORM 与领域对象之间的映射。
- `DBUnitOfWork` 负责数据库 session、事务生命周期和仓储集合装配；不得把业务规则塞入 UoW。
- Alembic 迁移仍放在 `api/alembic/`，不放入基础设施包。
- 一个仓储文件只实现一个清晰的仓储边界。若一个文件定义多个不同端口的仓储类，应按仓储边界拆文件。

### 2.2 外部能力适配器

```text
external/<能力>/
├── README.md
├── <provider>_<capability>.py  # 具体供应商或协议适配器
├── factory.py                  # 可选：单一端口的供应商选择
└── <responsibility>.py          # 可选：仅服务本能力的协作者
```

- 子目录按能力命名，如 `llm/`、`browser/`、`sandbox/`、`search/`、`sso/`、`file_storage/`。
- 每个具体适配器实现一个或一组紧密相关的内层端口；外部 SDK 类型不向领域层泄漏。
- 多供应商实现放在同一能力子包中；只有供应商自身文件继续膨胀或需要独立配置/依赖时，才增加供应商子包。
- 适配器工厂只处理该能力内部的供应商选择和构造。跨能力依赖、生命周期与应用服务装配由 `bootstrap/wiring/` 负责。
- 超时、有限重试、供应商异常归一化和可观测降级由适配器实现；是否启用某项业务能力仍由应用/领域策略和配置决定。

### 2.3 共享技术设施

`storage/` 仅容纳多个适配器或用例共同使用的技术基础设施，例如数据库/Redis 客户端、缓存、分布式锁、信号量、Pub/Sub 和跨 Worker 注册表。它不是业务代码收容目录。

- 新增共享组件时先确认它确实被多个调用方复用，且端口归属清楚。
- 以单一业务为核心的规则不得因为使用 Redis 就默认放进 `storage/`；业务策略留在 `domain/` 或 `application/`，Redis 实现通过端口接入。
- 当前平铺文件可按需渐进整理为 `clients/`、`cache/`、`coordination/`、`registries/` 等职责子包；只有出现真实规模或边界需要时才重组，不为对称搬迁存量文件。

### 2.4 其他基础设施包

- `connector/`：桌面本地节点的协议桥与传输适配，不承载 Agent 用例。
- `observability/`：采集运行指标和资源状态，不反向驱动业务流程。
- `security/`：加密、密钥包装等技术实现；密钥来源由配置或组合根注入。
- `logging/`：日志初始化与 handler 配置；业务模块使用 `logging.getLogger(__name__)`。
- `db_sanitize.py` 等根文件仅在职责单一且归属明确时保留；共享持久化行为增长后归入 `persistence/` 对应职责目录。

---

## 3. 依赖规则

```text
bootstrap/wiring ──构造并注入──▶ application / domain ports / infrastructure adapters
application ──────────────────▶ domain
infrastructure ───────────────▶ domain ports / domain models / core config
```

| # | 规则 | 判定方式 |
|---|---|---|
| I1 | `infrastructure/` 可以依赖 `domain/` 与 `core/`，不得依赖 `application/`、`interfaces/` 或 `bootstrap/` | `test_architecture_boundaries.py` |
| I2 | `domain/`、`application/`、`interfaces/` 不得导入具体基础设施实现；实现由组合根注入 | 架构边界测试 + code review |
| I3 | 端口由内层定义，适配器依赖端口；禁止为了复用实现而让领域包依赖 `infrastructure/` | 导入检查 |
| I4 | 不同能力的适配器不得互相构造具体适配器；协作通过端口/工厂注入并由组合根组装。纯函数式、无状态的底层技术工具（如凭证加解密）可被调用方直接依赖 | code review |
| I5 | 持久化跨仓储事务必须经 UoW；不得绕过仓储端口让应用或领域代码直接访问 ORM/session | code review + UoW 测试 |
| I6 | 禁止新增服务定位器、模块级可变依赖注册或隐式单例作为 DI 替代；存量运行时 Provider 按原端口使用，不扩大适用面 | code review |
| I7 | 适配器特有异常在本层归一化到内层定义的异常/结果；不得抛出 FastAPI/SDK 异常作为跨层契约 | 适配器单测 |

适配器需要缓存或连接池单例时，生命周期必须明确、可测试并由组合根或已有基础设施管理；不得把按请求变化的状态保存在进程级单例中。

---

## 4. 适配器内部拆分

### 4.1 适用条件

当一个适配器同时承担多个可独立描述的技术职责，或同一职责有多种实现路径时，按**协议/职责边界**拆分；不得按行数硬切、按每个私有方法拆类，或为了目录整齐建立空子包。

适配器子包内部推荐形态：

```text
<capability>/
├── <adapter>.py         # 对外适配器 facade，实现 domain port
├── <responsibility>.py  # 有独立职责的技术协作者
└── <provider>.py        # 仅在存在独立供应商实现时使用
```

- 对外 facade 保持稳定的端口实现；通过构造参数把明确的协作者注入进去。
- 协作者是基础设施私有实现，不成为 application 或其他业务域的公共入口。
- 同一适配器内共享的可变状态必须由 facade 或明确的 session/context 对象持有，并通过参数传递；禁止协作者间隐式读写全局状态。
- 只有在多个适配器确实共享同一技术机制时，才上提到 `storage/` 或所属能力包；不得建立 `common/`、`utils/`、`helpers/` 收容所。

### 4.2 按现有热点文件判断的职责切分示例

以下是职责识别示例，不要求一次性迁移存量文件：

| 文件 | 可识别的职责边界 | 对外入口保留 |
|---|---|---|
| `external/browser/playwright_browser.py` | 页面生命周期与导航、页面内容/无障碍快照、元素定位与交互；复用既有 `accessibility_snapshot.py`、`dialog_supervisor.py`、`visual_click.py` | `PlaywrightBrowser` 实现 `Browser` |
| `external/sandbox/docker_sandbox.py` | 容器生命周期/健康检查、文件传输、命令与进程操作 | `DockerSandbox` 实现 `Sandbox` |
| `external/llm/openai/` | 请求构建、流式/非流式响应归一化、思考/图片降级与重试策略 | `OpenAILLM` 实现 `LLM` |
| `persistence/sessions/repositories/db_session_repository.py` | 会话读写、事件查询/持久化、附件与记忆查询 | 仓储实现继续满足 `SessionRepository` |
| `persistence/skills/repositories/db_skill_catalog_repository.py` | 技能目录、版本/资源、安装状态与统计查询 | 仓储实现继续满足技能目录端口 |

若拆分要求改变端口语义、事务边界、外部协议或可观察行为，不能作为纯文件拆分处理，必须单独规格并评审。

### 4.3 体积门限

- 单个适配器入口建议不超过 400 行。
- 子包内单个实现文件不超过 600 行。
- 超过门限必须先列出职责表，再拆成可独立命名、可单独验证的技术职责；若确实不可拆，需在规格中说明原因、风险与后续处理计划。
- 文件规模只是拆分信号，不能作为改变行为或端口契约的理由。

---

## 5. 测试与可观测性

- 每个适配器有针对自身行为的测试；外部 SDK、网络和数据库通过可控替身/fixture 隔离，默认单测不依赖真实外部服务。
- 验证端口契约：成功、超时、重试耗尽、降级、取消/关闭等适配器支持的关键路径。
- Repository 测试覆盖领域对象映射、过滤/归属条件、分页排序及事务行为；UoW 单独验证提交、回滚、关闭与取消场景。
- 日志使用 `logging.getLogger(__name__)`；失败、重试、降级和恢复分支提供足够上下文，不记录密钥、凭证或不必要的个人数据。
- 新增或调整依赖边界时，运行 `tests/app/test_architecture_boundaries.py`；必要时加导入冒烟 `python -c "import app.main"`。

---

## 6. 命名与目录粒度

| 对象 | 规则 | 示例 |
|---|---|---|
| 外部能力目录 | 按能力名，`snake_case` | `browser/`、`file_storage/`、`message_queue/` |
| 供应商实现 | 明确供应商 + 能力或协议 | `minio_file_storage.py`、`llm/openai/`、`llm/anthropic/` |
| Repository 实现 | `db_<aggregate>_repository.py` / 能清楚表达实现的名称 | `db_session_repository.py` |
| 技术协作者 | 按机制/职责命名 | `dialog_supervisor.py`、`sandbox_cleanup.py` |
| 包入口 | `__init__.py` 只说明包用途，不做隐式依赖装配或大规模 re-export | — |
| 私有辅助 | 同一文件私有实现可用类/函数 `_` 前缀；不建文件级 `_module.py` | — |

只有当能力包内出现至少两个相邻职责文件，且子目录能表达稳定边界时才继续嵌套；不因“每层都要有 adapter/service/base”而造空层。

---

## 7. 存量迁移纪律

- 本规范约束新增实现；存量文件不因发布本规范而自动搬迁或拆分。
- 修改存量超限文件时，若任务涉及该职责，可以在独立规格中拆分；不得把无关功能混入结构整理。
- 纯结构拆分规格必须写清原职责、目标模块、端口/构造方式、行为等价证据、回滚方式和受影响 README。
- 一个 `tasks.md` 单元只处理一组可独立验证和回退的适配器；拆分前后保持公开 import、领域端口、响应/事件与数据库契约不变，除非另有批准的契约规格。
- 新增目录必须先有 README；新增、移动或删除文件同步更新所在目录 README 和本规范索引。README 中列出的模块与职责必须对应真实代码。

### 7.1 已识别的存量偏差

以下是当前可见的边界偏差，列出用于冻结依赖、方便后续单独收敛；不表示本次规范文档变更会同时改代码：

- `external/file_storage/factory.py` 直接获取 `storage.postgres` 的 UoW 工厂；后续调整时应由组合根注入该依赖。
- `external/sandbox/docker_sandbox.py` 直接依赖具体 `PlaywrightBrowser`；后续调整时应通过端口或工厂注入浏览器能力。

修改上述模块时，不得扩大这些耦合；若要收敛，按独立结构规格处理，并同步更新相应 README 与架构边界测试。

---

## 8. 禁止事项

1. 在基础设施层实现领域策略、权限决策或用例编排。
2. 让基础设施依赖 `application/`、`interfaces/` 或 `bootstrap/`。
3. 让领域/应用/接口层依赖具体数据库、Redis、SDK 或适配器实现。
4. 在 Repository/适配器内直接构造不属于自身职责的其他基础设施组件。
5. 绕过 UoW/仓储端口，在领域或应用代码中直接操作 SQLAlchemy session/ORM。
6. 通过 `utils/`、`common/`、`helpers/` 或 `misc/` 暂存归属不明的实现。
7. 按行数切文件、拆成无独立职责的空壳委托，或只为目录对称新增抽象。
8. 结构拆分时顺带更改外部协议、端口语义、数据库 schema 或重试/降级行为。

---

## 9. 检查清单

- [ ] 新增实现属于现有基础设施职责目录，没有平行层或占位子包。
- [ ] 外层适配器依赖内层端口；`infrastructure/` 不依赖 `application/`、`interfaces/`、`bootstrap/`。
- [ ] 适配器由组合根装配；共享能力通过端口或构造注入，不通过服务定位器偷取。
- [ ] ORM 仅在 persistence 中使用，跨仓储事务经过 UoW。
- [ ] 每个实现文件职责清楚；>600 行已有拆分或有规格化的豁免说明。
- [ ] 网络/SDK/数据库失败路径、超时与降级行为有测试和日志。
- [ ] 包 README、`infrastructure/README.md` 与 `.specs/README.md` 已同步。
- [ ] 依赖边界测试和 `import app.main` 冒烟通过（适用时）。
