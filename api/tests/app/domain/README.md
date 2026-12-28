# domain 测试

领域层模型、纯函数、提示词与语言链路测试；按业务域分子目录。

## 目录内容

| 路径 / 文件 | 覆盖内容 |
| --- | --- |
| `drive/` | 文件库权限解析纯规则（所有者 > 直接共享 > 祖先继承） |
| `files/` | 文件展示策略与媒体协调器 URL 处理 |
| `identity/` | 有效权限解析、权限作用面/可配置范围与联系方式模型 |
| `subscription/` | 订阅权益解析与超管/平台管理员套餐豁免纯函数（计划不是角色，不产出权限码） |
| `test_prompt_pack_parity.py` / `test_prompt_packs.py` / `test_prompt_pack_selection.py` | 中英提示词包一致性、manifest 门禁与按工作语言选择 |
| `test_agent_language.py` / `test_agent_language_registry.py` | 工作语言判定、语言登记表与语言块 |
| `test_internal_prompt_language.py` / `test_runtime_prompt_language.py` | 与解析器耦合的内部提示词与运行期文案语言选择 |
| `test_reply_language_guard.py` / `test_reply_language_wiring.py` | 最终回复语言纠偏与链路装配 |
| `test_ask_user_options.py` / `test_assistant_style.py` | 反问候选选项（`ASK_USER_OPTIONS_ENABLED`）与个性化语气/人设 |
| `test_drive_tool.py` / `test_tool_service_protocols.py` | 文件库工具与领域工具协议 |
| `test_image_types.py` / `test_image_compressor_port.py` | 图片格式判定与压缩端口契约 |
| `test_memory_extraction_provider.py` | 记忆抽取提供者 |
| `test_runtime_config_consumers.py` | 领域侧运行配置消费（memory/tool_loading/experiment 默认值、非法与缺失降级、沙箱回调配置入口） |
| `test_memory_key_facts.py` | `Memory.extract_key_facts` 行为特征（需求/步骤/工具/决策提取、去重与配额） |
| `test_metrics_persister_port.py` / `test_async_handle_registry_injection.py` | 指标持久化端口与异步句柄注入 |
| `test_planner_round_scope_redis.py` / `test_query_intent_classifier.py` | 规划轮次范围与查询意图分类 |
| `test_session_history_hydration.py` / `test_domain_errors.py` | 会话历史补全与领域异常 |
| `test_planner_react_flow_invoke.py` | PlannerReActFlow 拆分特征：状态机事件顺序、交付/验证门禁、看门狗终止、会话恢复与取消清理 |
| `test_base_agent_invoke.py` | BaseAgent 拆分特征：LLM 流式/非流式、工具缓存去重与熔断、串行/并行工具批次、挂起终止与最大迭代总结 |
| `test_react_agent_step_execution.py` | ReActAgent 拆分特征：步骤事件序列、无工具重试与幻觉门禁、错误重试耗尽、反问/简报/挂起/登录失效与 execute_step 清理 |
| `test_planner_agent_update_plan.py` | PlannerAgent 计划更新拆分特征：已完成前缀保留、步骤去重/继承/ID 收敛、修订说明、解析失败与全完成延展 |
| `test_agent_task_runner_lifecycle.py` | AgentTaskRunner 生命周期拆分特征：usage 作用域/累加器刷盘、事件泵与异常收口、等待提前返回、销毁与清理委托 |
| `test_mcp_runtime.py` | MCP 拆分特征：工具 schema 摘要/分发、重复轮询与非查询失败提示、管理器清理、注册表辅助、超时降级、鉴权判定与熔断恢复 |
| `test_memory_compression_content.py` | 工具内容压缩拆分特征：多模态/ToolResult 解包、浏览器/shell/文件/搜索/通用截断输出与空内容标记 |
| `test_react_agent_step_events.py` | ReActAgent 步骤执行异步路径：开始事件、反问转 WaitEvent 与事件顺序 |
| `test_replay_view_builder.py` | 轨迹回放聚合视图：完整率恒等、轮次/步骤/工具分组、摘要截断与轮次耗时 |

## 验证

```bash
cd api
python -m pytest tests/app/domain -q
```
