# domain/agents/tools

Agent 工具实现：搜索、文件、Shell、浏览器、MCP、A2A、技能与治理。

## 目录结构

```text
tools/
├── __init__.py  # 包入口
├── a2a.py  # A2A 客户端与工具
├── a2a_auth.py  # A2A出站鉴权 - 访问远程Agent的请求头构建与可委派性判定
├── a2a_card_cache.py  # A2A Agent Card 缓存统一入口
├── async_handle.py  # E3异步工具事件化: 挂起结果契约与唤醒消息构建(纯函数,无IO)
├── base.py  # 工具基类与声明装饰器
├── browser.py  # 工业级DOM浏览器工具 - 纯DOM结构驱动、语义化元素定位、SPA适配、阻塞元素自动消除
├── budget_tracker.py  # 工具调用预算会话级追踪器
├── concurrency.py  # 工具并发分类器 - 工具并行执行:判定工具是否可并行执行
├── deep_research.py  # 深度研究工具 - 迭代搜索+正文抓取+LLM洞察抽取+递归跟进
├── drive.py  # 文件库工具包: 列表/检索/读取/新建/修改(修改需会话级授权)
├── file.py  # 文件工具
├── knowledge.py  # 知识库工具包: Agent会话内检索用户知识库(FTS关键词召回)
├── loading_mode.py  # U7 工具加载模式配置
├── local_shell.py  # 本地节点工具包: Agent会话内操作用户桌面(local_node执行面)
├── mcp.py  # MCP 客户端管理与工具兼容门面（旧导入路径/符号再导出）。
├── mcp_helpers.py  # MCP 共享常量与纯函数辅助（错误码/登录失效判定/截断/schema/退避提示）。
├── mcp_client_manager.py  # MCPClientManager 门面（构造与状态）。
├── mcp_client_connect.py  # MCP 连接建立/鉴权/预检/清理 Mixin。
├── mcp_client_invoke.py  # MCP 任务级调用/重连/参数纠正/内容解析 Mixin。
├── mcp_tool.py  # MCPTool 工具包门面（schema/摘要/按需补装/后端分发）。
├── mcp_tool_async.py  # MCPTool 提示/异步回退/沙箱上传 Mixin。
├── mcp_connection_owner.py  # MCP 连接 owner 会话束与后台循环。
├── mcp_auth.py  # MCP服务鉴权策略 - 请求头构建的单一实现(B模式)
├── mcp_health.py  # E5 MCP per-server 健康与延迟采集(进程内排障视图)
├── mcp_registry.py  # MCP连接注册表(Owner-Task-per-connection,P2连接层核心)
├── mcp_resilience.py  # MCP韧性组件——熔断器纯状态机(单一职责,无IO依赖,可独立单测)
├── message.py  # 消息与提问工具(反问支持候选答案 options)。
├── pack_registry.py  # S3插件描述符与工具包注册表(注册层元数据,工具协议与执行器零改动)
├── query_refiner.py  # 搜索查询精简器 - 确定性约束关键词数量，提升搜索引擎召回质量
├── result_recall.py  # 溢出结果召回工具包(E4 Inline & Spill): 按句柄读回归档的超长工具结果
├── schema_i18n.py  # 工具 schema 英文描述目录(按工具名覆盖 function/参数描述)
├── search.py  # 联网搜索工具。
├── session_recall.py  # 跨会话召回工具包: Agent会话内检索当前用户的历史会话消息(L3全文召回)
├── shell.py  # 沙箱 Shell 工具。
├── skill.py  # SkillTool - Agent可调用的技能工具，提供技能列表、匹配、指南获取能力
├── skill_authoring.py  # 技能沉淀工具包 - Agent 会话内保存可复用方法
├── task_callback.py  # 异步任务回调通知工具()
├── tool_approval.py  # Q3工具治理: 工具审批门禁(ask_first)与审计留痕
├── tool_effect.py  # Q3工具治理: 工具调用效果分级(read/write/dangerous)
├── tool_result_archiver.py  # 超长工具结果外置归档器(truncate-and-store, 借鉴Hermes web_tools管道)
├── tool_search.py  # MCP工具搜索结果解析工具模块
├── user_memory.py  # 用户长期记忆工具包(L2, 双形态升级方案轨道三M1)
├── worker_budget.py  # S1 Coordinator-Worker: 子预算切分策略。
└── worker_delegate.py  # S1 Coordinator-Worker: 本地Worker委派工具(delegate_workers)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a.py` | A2A 客户端与工具 |
| `a2a_auth.py` | A2A出站鉴权 - 访问远程Agent的请求头构建与可委派性判定 |
| `a2a_card_cache.py` | A2A Agent Card 缓存统一入口 |
| `async_handle.py` | E3异步工具事件化: 挂起结果契约与唤醒消息构建(纯函数,无IO) |
| `base.py` | 工具基类与声明装饰器 |
| `browser.py` | 工业级DOM浏览器工具 - 纯DOM结构驱动、语义化元素定位、SPA适配、阻塞元素自动消除 |
| `budget_tracker.py` | 工具调用预算会话级追踪器 |
| `concurrency.py` | 工具并发分类器 - 工具并行执行:判定工具是否可并行执行 |
| `deep_research.py` | 深度研究工具 - 迭代搜索+正文抓取+LLM洞察抽取+递归跟进 |
| `drive.py` | 文件库工具包: 列表/检索/读取/新建/修改(修改需会话级授权) |
| `file.py` | 文件工具 |
| `knowledge.py` | 知识库工具包: Agent会话内检索用户知识库(FTS关键词召回) |
| `loading_mode.py` | U7 工具加载模式配置：配置段与环境变量由组合根经运行期能力端口提供，领域侧负责解析与非法值降级 |
| `local_shell.py` | 本地节点工具包: Agent会话内操作用户桌面(local_node执行面) |
| `mcp.py` | MCP 客户端管理与工具兼容门面。 |
| `mcp_helpers.py` | MCP 共享常量与纯函数辅助。 |
| `mcp_client_manager.py` | MCPClientManager 门面。 |
| `mcp_client_connect.py` | MCP 连接建立/鉴权/预检/清理 Mixin。 |
| `mcp_client_invoke.py` | MCP 调用/重连/解析 Mixin。 |
| `mcp_tool.py` | MCPTool 工具包门面。 |
| `mcp_tool_async.py` | MCPTool 提示/异步回退/沙箱上传 Mixin。 |
| `mcp_connection_owner.py` | MCP 连接 owner 与会话束。 |
| `mcp_auth.py` | MCP服务鉴权策略 - 请求头构建的单一实现(B模式) |
| `mcp_health.py` | E5 MCP per-server 健康与延迟采集(进程内排障视图) |
| `mcp_registry.py` | MCP连接注册表(Owner-Task-per-connection,P2连接层核心) |
| `mcp_resilience.py` | MCP韧性组件——熔断器纯状态机(单一职责,无IO依赖,可独立单测) |
| `message.py` | 消息与提问工具；`message_ask_user` 可携带候选答案 `options`（开关 `ASK_USER_OPTIONS_ENABLED` 关闭时 schema 不暴露该参数）。 |
| `pack_registry.py` | S3插件描述符与工具包注册表(注册层元数据,工具协议与执行器零改动) |
| `query_refiner.py` | 搜索查询精简器 - 确定性约束关键词数量，提升搜索引擎召回质量 |
| `result_recall.py` | 溢出结果召回工具包(E4 Inline & Spill): 按句柄读回归档的超长工具结果 |
| `schema_i18n.py` | 工具 schema 英文描述目录：`BaseTool.get_tools(language)` 按工具名覆盖 function/参数描述，未登记项回退中文 |
| `search.py` | 联网搜索工具。 |
| `session_recall.py` | 跨会话召回工具包: Agent会话内检索当前用户的历史会话消息(L3全文召回)，同源分叉/派生家族整体隔离 |
| `shell.py` | 沙箱 Shell 工具：回调地址与 P11 回调开关来自 `app.core.config`，工作目录与 wrapper 路径复用 `domain/ports/sandbox/contract.py` 契约。 |
| `skill.py` | SkillTool - Agent可调用的技能工具，提供技能列表、匹配、指南获取能力 |
| `skill_authoring.py` | 技能沉淀工具包 - Agent 会话内保存可复用方法 |
| `task_callback.py` | 异步任务回调通知工具() |
| `tool_approval.py` | Q3工具治理: 工具审批门禁(ask_first)与审计留痕 |
| `tool_effect.py` | Q3工具治理: 工具调用效果分级(read/write/dangerous) |
| `tool_result_archiver.py` | 超长工具结果外置归档器(truncate-and-store, 借鉴Hermes web_tools管道) |
| `tool_search.py` | MCP工具搜索结果解析工具模块 |
| `user_memory.py` | 用户长期记忆工具包(L2, 双形态升级方案轨道三M1) |
| `worker_budget.py` | S1 Coordinator-Worker: 子预算切分策略。 |
| `worker_delegate.py` | S1 Coordinator-Worker: 本地Worker委派工具(delegate_workers) |

> 语言：工具返回给 LLM 的运行期提示与错误引导（MCP 连接/熔断/超时/登录失效、A2A 调用与委派校验、技能列表/匹配/指南/沉淀、知识库、长期记忆、跨会话召回、结果归档、浏览器操作与预算、本机文件/应用操作、Shell 与 task_wait 心跳/超时/取消、审批拦截等）经 `app.domain.agents.language.active_language()` 取当前步骤工作语言，中英渲染。工具 schema（function/参数描述）由 `schema_i18n.TOOL_SCHEMA_EN` 覆盖，`get_tools(language)` 选择中英版本；MCP 工具描述由外部服务提供，不参与本地覆盖；`_INBOUND_SUGGESTIONS` 为 A2A 外部机器契约，保持中文。

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/agents/README.md](../README.md)
