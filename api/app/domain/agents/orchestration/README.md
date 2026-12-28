# domain/agents/orchestration

Planner / ReAct Agent 与 PlannerReAct 主流程。

## 目录结构

```text
orchestration/
├── __init__.py  # 包入口
├── base_flow.py  # Flow 基类与状态定义。
├── plan_update_policy.py  # 条件化计划更新策略(Batch 30 / )
├── planner_agent.py  # 规划 Agent 门面（创建/更新计划入口、步骤合并辅助与工具摘要）。
├── planner_update_mixin.py  # 计划更新 Mixin（更新 query 构建、JSON 解析、步骤合并与修订说明）。
├── planner_react_flow.py  # Planner→ReAct→Summarize 流程门面（构造、invoke 顺序编排、预算与状态文案）。
├── planner_react_flow_constants.py  # 流程共享常量与默认实例（原模块同名再导出）。
├── planner_react_flow_context.py  # 运行期上下文与提示词注入（历史补种、关键事实、话题切换、交付物/能力摘要）。
├── planner_react_flow_skills.py  # 本轮选择/附件技能提示与脚本路径提示注入。
├── planner_react_flow_state.py  # 任务工作笔记、阶段切换状态块、轮次交付物扫描与兜底摘要。
├── planner_react_flow_phases.py  # 轮次准备与 planning/executing/updating 阶段编排。
├── planner_react_flow_summary.py  # summarizing 阶段：扫描合并、交付门禁、判据核验与交付兜底。
├── react_agent.py  # ReAct 执行 Agent 门面（系统提示、execute_step 包装与步骤执行主流程）。
├── react_agent_constants.py  # ReAct 共享常量（重试/超时/强制轮/研究关键词等）。
├── react_agent_events.py  # 提问/跟进询问识别与 message_ask_user 事件构建辅助（原模块再导出）。
├── react_agent_query.py  # 执行 query 构建 Mixin（前序摘要、能力/合并/重试/多模态引导）。
├── react_agent_summary.py  # summarize、最终语言纠偏与末步晋升 Mixin。
└── react_agent_step.py  # 单步骤事件分发、结果解析、重试与收口 Mixin。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `base_flow.py` | Flow 基类与状态定义。 |
| `plan_update_policy.py` | 条件化计划更新策略(Batch 30 / ) |
| `planner_agent.py` | 规划 Agent 门面。 |
| `planner_update_mixin.py` | 计划更新解析/合并 Mixin。 |
| `planner_react_flow.py` | Planner→ReAct→Summarize 流程门面。 |
| `planner_react_flow_constants.py` | 流程共享常量与默认实例。 |
| `planner_react_flow_context.py` | 运行期上下文与提示词注入 Mixin。 |
| `planner_react_flow_skills.py` | 技能提示注入 Mixin。 |
| `planner_react_flow_state.py` | 任务状态与轮次交付物 Mixin。 |
| `planner_react_flow_phases.py` | 轮次准备与规划/执行/更新阶段 Mixin。 |
| `planner_react_flow_summary.py` | 总结阶段与交付门禁 Mixin。 |
| `react_agent.py` | ReAct 执行 Agent 门面。 |
| `react_agent_constants.py` | ReAct 共享常量。 |
| `react_agent_events.py` | 提问/跟进询问识别与反问事件辅助。 |
| `react_agent_query.py` | 执行 query 构建 Mixin。 |
| `react_agent_summary.py` | 汇总与最终交付 Mixin。 |
| `react_agent_step.py` | 单步骤事件处理与收口 Mixin。 |

## 回复语言与提示词包

- `planner_agent.py`：`create_plan` 先判定工作语言（本次消息 → 历史用户消息 → 默认 `en`），再选提示词包，并用判定值覆盖模型回填的 `plan.language`；`update_plan` 沿用该语言。
- `react_agent.py`：按 `plan.language` 切换系统提示词与执行模板；`summarize(language=...)` 由流程传入，汇总模板随语言切换。
- 语言块通过 `with_language_block()` 追加在 query 前，不改模板占位符；`REPLY_LANGUAGE_MODE=off` 时固定中文包且不追加，保持改造前逐字一致。
- 最终交付纠偏：`REPLY_LANGUAGE_GUARD_ENABLED=on` 且交付正文与工作语言不符时，`_guard_final_text` 最多重写一次（超时/失败保留原文）；缺省关闭，不产生额外 LLM 调用。
- 过程状态文案：`planner_react_flow.py` 的交付门禁/验收修复/降级交付/看门狗终止等用户可见提示经 `status_text()` 按 `plan.language` 渲染；看门狗规则原因与用户说明同样随语言切换。`plan.language` 为空（开关关闭或遗留计划）时固定中文原文，保持改造前逐字一致。
- 话题切换判定：`planner_react_flow._detect_topic_shift` 的判定提示词按本轮消息语言选择 `_ZH` / `_EN`；开关关闭固定中文。
- 运行期注入：系统提示注入块（MCP/A2A/知识库清单、长期记忆、技能索引、历史摘要、历史交付物、技能指南）与 ReAct 前序步骤/图片/重试/MCP 引导按工作语言渲染；机器契约标记（`[用户长期记忆]`/`[历史操作摘要]`/`[执行面更新]`/`[附件技能提示: ]`/`[技能指南: ]` 等）保持原样。
- 会话内历史补种：`_hydrate_memory_from_session_events` 在Agent记忆完全缺少对话消息时，从当前会话事件流补齐最近对话（用户消息 + 最终/提问助手回复），避免直答通道轮次之后紧接的完整Agent轮次误判“上下文没有历史对话”而改用跨会话召回；已有记忆（工具轨迹、压缩摘要、话题切换重置结果）不重复补种。
- 步骤进度与结果兜底：ReAct 的 `执行中(已完成N次工具调用)`、步骤失败/重试、无工具幻觉拦截、结果解析降级等 `StepEvent`/`step.result` 文案按 `plan.language` 渲染；`verify_batch_completeness(step, language)` 的批量校验提示同步中英；异步工具引导按语言选择 `ASYNC_TOOL_GUIDE_ZH/_EN`。
- 技能索引：`SkillsPromptCache.get_prompt(session_id, language)` 的“最近使用”块按工作语言渲染；语言包切换重建系统提示词时经 `_skills_prompt` 重新拼接，避免技能索引丢失（`REPLY_LANGUAGE_MODE=off` 时保持构造期中文）。
- 工具 schema：`BaseTool.get_tools(language)` 按工作语言返回中英 schema；Planner 工具摘要（类别名、条目描述、无工具兜底）与 ReAct 工具绑定均随语言切换（执行期取 `active_language()`，规划期取提示词包语言）。
- `react_agent.py` 的 summarize 心跳文案（`正在整理最终结果`）随 `summarize(language=...)` 切换。
- 反问候选答案：`react_agent._build_ask_message` 在 `ASK_USER_OPTIONS_ENABLED=on` 时把 `message_ask_user.options` 规范化后写入 `MessageEvent.ask_options`；关闭时事件与改造前一致（空列表）。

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
