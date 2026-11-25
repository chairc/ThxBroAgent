# 应用层目录规范（`app/application/`）

> 定位：`CONSTITUTION.md` 的后端应用层展开细则，约束 `api/app/application/<业务域>/` 内部的目录形态。
> 优先级：`CONSTITUTION.md` > 本文件 > `api/app/README.md`。
> 性质：约定与判据，不含具体业务实现。存量结构按 C10 最小改动渐进收敛，不因本文件单独发起大范围搬迁。

---

## 1. 为什么需要统一

`application/` 的每个业务域都是"用例编排"，但落地形态各不相同：有的平铺若干 `*_service.py`，有的用门面 + 子服务，有的用门面 + 子包 + mixin。形态不统一带来三个问题：

1. **找不到**：同一个规模的文件，有的在包根、有的在 `services/`、有的在能力子包，新人只能靠全文搜索。
2. **切不干净**：单文件涨到 600+ 行才发现没有可拆的边界，只能按行号硬切。
3. **装配歧义**：不清楚哪些类是对外契约、哪些只能由组合根构造，容易在业务代码里直接 import 别人域的子包。

本文件给出**默认骨架 + 三种分支形态 + 升级判据**，让"新文件放哪里"有唯一答案。

---

## 2. 三种既有形态评估

| 维度 | `admin/` | `agents/` | `automation/` |
|---|---|---|---|
| 包根文件 | `admin_service.py`、`models.py`、`system_settings_service.py` | `agent_service.py`、`direct_reply_runner.py`、`queued_execution_service.py` | `service.py`、`base.py`、`constants.py` |
| 二级结构 | `services/` 单层平铺，按资源 | `chat/ context/ lifecycle/ runtime/ task/`，按运行时角色 | `scheduling/ templates/ events/ routines/ executions/`，按业务能力 |
| 拆分手段 | 独立子服务类 + 门面委托 | mixin 组合 | mixin 组合 + 独立服务类 |
| 共享基座 | `services/base.py`：UoW、prompt_cache、logger | 无显式基类；`runtime/shared.py` 承担共享状态 | `base.py`：UoW、归属校验、logger；`constants.py` 共享常量 |
| 单文件最大行数 | 527 | 579 | 620 |
| 主要长处 | 对外 API 稳定；按资源定位快；子服务可独立构造与测试 | 职责切分最细；长流程阶段清晰；单文件最小 | 业务能力可见；共享基座显式；独立服务类可被组合根装配 |
| 主要局限 | 单一 `services/` 平铺，资源再增长会二次膨胀；无流程阶段概念 | 子包名是技术角色，跨域不可复用；mixin 之间隐式共享 `self` 状态 | mixin 与独立类混布；子包命名混用能力与资源；门面只是成员汇总 |

### 2.1 结论

**`automation/` 最接近通用骨架**：包根职责干净（门面 + 共享基座 + 常量），二级目录按业务能力切分，并保留了可独立装配的服务类。它的不足正好由另外两者补足：

- 从 `admin/` 吸收：**每个资源 = 一个可独立构造的类 + 门面只做委托**，避免把 CRUD 全都塞进 mixin。
- 从 `agents/` 吸收：**单条长流程按运行时阶段分子包**，避免一个"能力"子包继续膨胀成 600 行。

因此默认骨架取 `automation` 形态，`admin` 与 `agents` 作为两种受控分支，而不是并存的三套做法。

---

## 3. 默认骨架

```text
api/app/application/<业务域>/
├── __init__.py           # 只写包用途，不做 re-export 聚合
├── service.py            # 域门面：装配子能力 + 对外用例入口
├── base.py               # 可选：域内共享基类（依赖注入、logger、归属/权限校验）
├── constants.py          # 可选：域内共享常量与枚举
├── models.py             # 可选：应用层输入/输出模型
└── <capability>/         # 业务能力子包（至少两个才建）
    ├── __init__.py
    ├── <name>_service.py # 该能力主类：可独立构造、可独立测试
    └── <helper>.py       # 可选：同能力私有辅助，不跨子包复用
```

**包根白名单**：`__init__.py`、`service.py`、`base.py`、`constants.py`、`models.py`。
除此之外的 `.py` 必须进子包。禁止在包根继续新增 `xxx_service.py`（存量的允许保留，随该域下次实质重构收敛）。

**门面职责**：装配子能力、公开用例方法、跨域调用的唯一入口。门面方法只做参数整理与委托，不承载业务规则；门面超过 400 行说明该域该拆子包了。

---

## 4. 三种分支形态

### 4.1 资源型（来自 `admin/`）

适用：以管理/CRUD 为主，资源边界天然清晰（用户、资产、MCP、A2A、权限、用量）。

```text
<domain>/
├── service.py
├── base.py
└── services/
    ├── user_<domain>_service.py
    ├── asset_<domain>_service.py
    └── ...
```

规则：

- 一个资源一个类，继承 `base.py` 的共享基类，只依赖注入的 `uow_factory` / 缓存等横切依赖。
- 门面为每个公开方法生成一行委托，签名与子服务一致，避免签名漂移。
- 跨资源协作只允许"上层资源 → 下层资源"单向（如删除用户需调用资产处置），不得互相回调。

### 4.2 流程型（来自 `agents/`）

适用：一条长流程贯穿全域，阶段可命名且顺序稳定（聊天轮次、任务生命周期）。

```text
<domain>/
├── service.py
└── <stage>/
    ├── <stage>_service.py   # 主类，或该阶段 mixin
    └── ...
```

规则：

- 子包名用阶段/角色名词（`chat/ context/ lifecycle/ runtime/ task/`），不用 `utils/ common/ helpers/`。
- 阶段之间只通过主类显式声明的方法协作；mixin 共享的 `self` 状态必须在共享基类或主类中集中声明并注释用途，禁止"A 阶段写入、B 阶段隐式读取"却无文档。
- 单个阶段主类超过 600 行时，按"读/写/外部调用"再拆文件，不拆阶段。

### 4.3 能力型（默认，来自 `automation/`）

适用：域内有多个可独立命名的业务能力，彼此不是线性流程。

```text
<domain>/
├── service.py
├── base.py
├── constants.py
└── scheduling/  templates/  events/  routines/  executions/
```

规则：

- 子包按业务能力命名，名词或动名词，复数优先（`templates/`、`executions/`）。
- 每个子包内保留一个可独立构造的主类；仅当该能力自身有 4 个以上阶段时，才升级为 4.2 的 mixin 组合。
- 子包内辅助文件只服务本能力；被两个能力共用时上提到 `base.py` / `constants.py` / `models.py`。

### 4.3.1 无门面型

适用：域内各能力彼此独立，由组合根与路由分别装配，不存在跨能力编排。

```text
<domain>/
├── __init__.py
├── models.py            # 可选
└── <capability>/service.py
```

规则：

- 不建只做转发的 `service.py` 门面（属于"为目录对称新增抽象"，违反 C10）。
- 各能力子包主类即对外契约；新增跨能力编排时才引入门面。
- 子包命名按业务能力，不用技术类型。

### 4.4 单服务域

只有一项职责的域，直接收敛为 `<domain>/service.py`，不再套子包；配套 `models.py` 保留在包根。文件超过 600 行时按"读/写/外部调用"拆分内部文件，作为独立规格处理，不阻断目录规范落地。

> 存量超限文件（如单文件千行级服务）在目录重建时只做位置调整，体积门限登记为遗留项，由长文件拆分规格单独处理。

---

## 5. 依赖与可见性

```text
interfaces / bootstrap
        │  （只允许 import 门面，或由组合根装配子包主类）
        ▼
application/<domain>/service.py
        │
        ▼
application/<domain>/<capability>/
        │
        ▼
base.py · constants.py · models.py
```

| # | 规则 | 判定方式 |
|---|---|---|
| D1 | 包内依赖单向：门面 → 子包 → 共享文件；子包不得 import 门面 | 导入检查 |
| D2 | 同域子包之间禁止横向 import；需要协作时经门面方法注入或上提共享层 | 导入检查 |
| D3 | 跨业务域只依赖对方的 `service.py` 门面，禁止 import 对方子包内模块 | code review + 导入检查 |
| D4 | 组合根（`bootstrap/`）可以装配子包内的独立服务类；`interfaces/` 与其它业务域不得这样做 | code review |
| D5 | 应用层不得 import `interfaces/`、`infrastructure/`（存量冻结清单只减不增） | `test_architecture_boundaries.py` |
| D6 | 共享横切依赖（UoW 工厂、缓存、配置）只从 `base.py` 获取，不在各子服务里重复声明 | code review |

> 现有 `bootstrap/wiring/automation.py` 与 `interfaces/http/automation/routine_routes.py` 直接引用 `routines/service.py`：前者合规（组合根装配），后者属存量偏差，随该路由下次改动收敛到门面。

---

## 6. 命名与粒度

| 对象 | 规则 | 示例 |
|---|---|---|
| 域包 | 业务域单数或领域惯用名，`snake_case` | `agents/`、`automation/`、`user_services/` |
| 门面文件 | `service.py`；类名 `<Domain>Service` | `AutomationService` |
| 能力子包 | 名词/动名词，复数优先 | `scheduling/`、`executions/`、`templates/` |
| 子包主类文件 | `<name>_service.py` / `<name>_runner.py` / `<name>_subscriber.py` | `scheduler.py`（类 `TaskScheduler`） |
| 辅助文件 | 以职责命名，不用 `utils/wrapper/helper` | `dispatch.py`、`queries.py` |
| 私有前缀 | 禁止文件级 `_` 前缀（`__init__.py` 除外） | — |
| 模型 | 应用层 DTO 放 `models.py`；领域模型仍在 `domain/` | `admin/models.py` |

**体积门限**：门面 ≤ 400 行；子包单文件 ≤ 600 行；超过时按本文件第 4 节拆分，不得按行号硬切。

---

## 7. 升级判据（什么时候动目录）

| 现状 | 动作 |
|---|---|
| 域内 ≤ 3 个文件且单文件 < 300 行 | 允许平铺（`a2a/`、`files/`、`knowledge/`、`projects/`、`skills/`、`status/`、`app_config/` 现状） |
| 出现第二个可独立命名的职责 | 建能力子包，把新职责放进去；包根保持白名单 |
| 单个 `*_service.py` > 400 行 | 先按资源拆为独立子服务（4.1），再考虑子包化 |
| 单个文件 > 600 行 | 必须拆分；拆不动说明边界没找对，先回规格写清职责表 |
| 一条流程跨 4 个以上阶段 | 采用 4.2 流程型，按阶段建子包 |
| 域内出现 `utils/`、`common/` | 视为设计未完成，找出真实归属后再落盘 |

**迁移纪律**：目录重组属于结构变更，必须单独 `spec.md`（行为等价、纯移动、引用全量更新、导入冒烟 + 回归数字），不得混入功能改动。存量平铺域不需要为对齐规范而单独搬迁。

---

## 8. 禁止事项

1. 包根堆多个 `*_service.py` 而不建子包（本规范生效后新增即违规）。
2. 建 `common/`、`utils/`、`helpers/`、`misc/` 作为收容所。
3. 为目录对称新建空子包或无主类的占位文件。
4. 同域内子包互相 import，形成隐式环。
5. 门面写业务规则，或子包绕过门面直接暴露给其它域。
6. mixin 之间隐式共享可变状态且不写注释声明归属阶段。
7. 一个域同时存在两套同类逻辑（新旧门面、两套子服务）。

---

## 9. 检查清单

- [ ] 包根只有白名单文件；新增业务文件落在子包。
- [ ] 每个子包有且仅有一个对外主类；辅助文件不跨子包复用。
- [ ] 门面只做装配与委托；公开方法与子能力签名一致。
- [ ] 跨域依赖只指向对方 `service.py`；无子包穿透引用。
- [ ] 无 `utils/common/helpers`；无文件级 `_` 前缀。
- [ ] 门面 ≤ 400 行、子包单文件 ≤ 600 行。
- [ ] `python -c "import app.main"` 与架构边界测试通过。
