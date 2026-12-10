# Agent 领域包（`app/domain/agents`）

Agent 规划、执行、工具装配与交付验收的领域实现，位于 `api/app/domain/` 下，向上被 `application` 层调用，向下仅依赖同层模型与 `domain/ports`。

## 目录结构

```
agents/
├── core/            # 内核基础：Agent 基类、Token 计数、LLM 档位、MCP 事件总线
├── runtime/         # 运行时：任务运行、沙箱引导、执行环境、进展监督
├── orchestration/   # 编排：Planner / ReAct Agent 与 PlannerReAct 流程
├── classification/  # 分类判定：查询意图、任务类型、技能提炼
├── delivery/        # 交付防线：完成核对、交付验收、JSON 清洗、失败指引
├── context/         # 上下文：前序步骤上下文、轮次信号
├── models/          # 领域模型：工具结果、检索结果、深度研究、审计留痕
├── prompts/         # 提示词：中英双包（中文母版 + 英文改写）、公共片段与同步门禁
├── repositories/    # 仓储协议：工具审计留痕
├── retrieval/       # 检索增强：查询扩展、LLM 重排、共用检索管道
├── language.py      # 工作语言判定：语言登记表、脚本识别、语言块、过程状态文案与回复校验
├── personality.py   # 用户回复风格：语气/人设预设与 <thxbro_style> 运行期注入块
├── errors.py        # 领域异常：工具/服务失败的统一异常类型
└── tools/           # 工具实现：搜索、文件、Shell、浏览器、MCP、A2A 等
```

## 模块职责

### 根模块

| 模块 | 职责 |
| --- | --- |
| `language.py` | 工作语言判定：登记表 `LANGUAGE_PROFILES`、`detect_message_language`、`resolve_working_language`、`resolve_session_working_language`（按会话历史补判）、`build_language_block`、`status_text`（用户可见过程状态文案中英表）、`pick_localized`（中英二选一）、`active_language`/`set_active_language`（工具层当前步骤语言）、`check_reply_language` |
| `personality.py` | 用户回复风格（设置-个性化）：5 档语气与 4 套预设人设的中英指令、`build_style_block`（默认设置返回空串，中英按工作语言选择）、`with_style_block`（直答链路前置） |

### errors

| 模块 | 职责 |
| --- | --- |
| `errors.py` | `ToolNotFoundError` / `AgentServiceError`：领域工具失败异常（基类 `DomainError` 位于 `app.domain.errors`），`str(e)` 返回用户可读原因，由接口层映射为统一响应体 |

### core

| 模块 | 职责 |
| --- | --- |
| `agent_base.py` | `BaseAgent`：LLM 流式调用、工具调用解析与执行、上下文压缩、预算提示、消息修复 |
| `token_counter.py` | 基于 tiktoken 的 Token 计数，供记忆压缩阈值判定 |
| `llm_tier_router.py` | 快慢模型档位解析，轻量任务路由到轻快档模型 |
| `mcp_event_bus.py` | MCP 服务端推送事件总线，后台分发并隔离单个订阅者异常 |

### runtime

| 模块 | 职责 |
| --- | --- |
| `agent_task_runner.py` | 单轮会话后台任务：沙箱准备、Skills 同步、工具装配、Flow 执行、事件产出、交付物扫描、取消与看门狗收口 |
| `sandbox_bootstrap.py` | 运行时引导：`ensure_sandbox`、技能脚本增量同步、A2A/MCP 初始化与资源清理 |
| `execution_env.py` | 执行环境路由：执行面快照、环境提示词、检索路由引导 |
| `watchdog_service.py` | 进展监督：规则层重复/失败检测 + 语义层停滞判定，按梯度介入 |

### orchestration

| 模块 | 职责 |
| --- | --- |
| `planner_agent.py` | 规划 Agent：把目标拆解为步骤，并按策略更新计划 |
| `react_agent.py` | ReAct Agent：按步骤循环执行思考、工具调用与观察 |
| `base_flow.py` | `BaseFlow` 与 `FlowStatus` 状态机定义 |
| `planner_react_flow.py` | 主流程：规划 → 执行 → 更新 → 汇总，装配工具与各类防线 |
| `plan_update_policy.py` | 计划更新跳过策略与连续跳过上限 |

### classification

| 模块 | 职责 |
| --- | --- |
| `query_intent_classifier.py` | 查询意图分类：`chitchat` / `simple_qa` / `complex`，关键词 + LLM 三层降级 |
| `task_type_classifier.py` | 任务类型识别，供工具预算按任务类型动态调整 |
| `skill_extract_judge.py` | 判断本轮问答是否值得沉淀为可复用技能 |

### delivery

| 模块 | 职责 |
| --- | --- |
| `completion_gate.py` | 完成核对：只读汇总未完成项，只提示不阻断 |
| `deliverable_verifier.py` | 计划验收判据的机器核验（文件存在 / 内容包含） |
| `deliverable_validator.py` | 最终交付验收入口，确定性判据拦截、概率性信号观测 |
| `delivery_json_sanitizer.py` | 交付 JSON 泄漏清洗与载荷恢复 |
| `batch_verifier.py` | 批量任务完整性校验（量化目标与实际完成数比对） |
| `tool_call_verifier.py` | 工具调用强制校验，防止"未执行却声称完成"的幻觉 |
| `failure_guidance.py` | 失败卡片文案与动作映射（纯函数） |

### context

| 模块 | 职责 |
| --- | --- |
| `step_context_builder.py` | 构建前序步骤上下文与已生成文件清单 |
| `turn_signals.py` | 事件到轮次信号（等待原因 / 失败摘要）的纯函数派生 |

### models

| 模块 | 职责 |
| --- | --- |
| `tool_result.py` | 工具执行结果统一载体 `ToolResult[T]`，跨层共享 |
| `search.py` | 搜索命中条目与结果集合，含 URL 规范化 |
| `research.py` | 深度研究洞察 / 上下文 / 总结模型 |
| `tool_audit.py` | 工具调用审计留痕模型 |

### prompts

| 模块 | 职责 |
| --- | --- |
| `system.py` | 系统提示词核心 |
| `planner.py` | 规划阶段提示词 |
| `react.py` | 执行阶段提示词 |
| `fragments/` | 公共提示词片段包：附件、交付、执行、数据工具、技能、看门狗、自动化分类存放 |

### repositories / retrieval

| 模块 | 职责 |
| --- | --- |
| `repositories/tool_audit_repository.py` | 工具审计仓储协议，实现位于 `infrastructure/persistence/agents/` |
| `retrieval/pipeline.py` | 三线检索共用管道：查询扩展 → 宽召回 → LLM 重排 |
| `retrieval/query_expansion.py` | 查询扩展词生成 |
| `retrieval/llm_rerank.py` | 轻量 LLM 重排与降级 |

### tools

工具统一继承 `tools/base.py` 的 `BaseTool`，方法通过 `@tool` 装饰器声明 schema，并由 `tools/pack_registry.py` 的 `TOOL_PACKS` 做包级注册。按能力可分：

- 检索与信息：`search.py`、`deep_research.py`、`knowledge.py`、`session_recall.py`、`user_memory.py`、`result_recall.py`、`query_refiner.py`
- 执行与文件：`shell.py`、`local_shell.py`、`file.py`、`browser.py`
- 协议与集成：`mcp*.py`、`a2a*.py`、`message.py`、`task_callback.py`
- 技能与协作：`skill.py`、`skill_authoring.py`、`worker_delegate.py`、`worker_budget.py`
- 治理与运行：`tool_approval.py`、`tool_effect.py`、`tool_result_archiver.py`、`budget_tracker.py`、`concurrency.py`、`loading_mode.py`、`pack_registry.py`

## 主执行链路

```
AgentService.chat
  → runtime.agent_task_runner.AgentTaskRunner
      → core.agent_base.BaseAgent（LLM 调用与工具执行）
      → orchestration.planner_react_flow.PlannerReActFlow
          → orchestration.planner_agent.PlannerAgent（规划 / 更新计划）
          → orchestration.react_agent.ReActAgent（逐步执行）
          → tools.*（实际工具调用）
      → delivery.*（完成核对、交付验收、失败指引）
      → context.* / classification.*（上下文构建、意图与任务分类）
```

简单问答走轻量直答链路，不创建沙箱任务，也不进入上述 Flow。

## 命名与分层约定

- 包目录使用小写职能名：`core`、`runtime`、`orchestration`、`classification`、`delivery`、`context`、`models`、`prompts`、`repositories`、`retrieval`、`tools`。
- 模块统一 `snake_case`，取消私有 `_` 前缀，仅保留 `__init__.py`。
- 按角色使用稳定后缀：`*_agent`（Agent 实现）、`*_flow`（流程）、`*_service`（常驻服务）、`*_classifier`（分类器）、`*_verifier` / `*_validator` / `*_gate` / `*_sanitizer`（验收与防线）、`*_router` / `*_counter` / `*_bus`（基础设施）、`*_builder` / `*_signals` / `*_policy` / `*_guidance`（纯函数组件）。
- 全部使用绝对导入（`app.domain.agents.<子包>.<模块>`）；统一从具体模块导入，仅 `retrieval/__init__.py` 提供本包公共导出。
- 依赖只能向内：本包不得导入 `application`、`interfaces`、`infrastructure`；跨层能力通过 `app/domain/ports` 的 Protocol 获取。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增 Agent 或流程 | `orchestration/`，文件后缀 `_agent.py` / `_flow.py` |
| 新增意图、任务或质量分类器 | `classification/` |
| 新增交付校验、清洗或失败文案 | `delivery/` |
| 新增运行时组件、执行环境能力 | `runtime/` |
| 新增上下文构建或事件信号派生 | `context/` |
| 新增工具 | `tools/`，继承 `BaseTool`、使用 `@tool`，并注册到 `pack_registry.TOOL_PACKS` |
| 新增跨层数据结构 | `models/` |
| 新增提示词 | `prompts/`，公共片段放 `prompts/fragments/` 对应类别模块；改中文母版必须同步 `prompts/en/` 并刷新 `manifest --sync` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

新增或移动模块后，建议额外做一次全包导入冒烟，确认无循环导入与遗漏引用：

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.agents as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("agents import ok")
PY
```
