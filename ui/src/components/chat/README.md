# 会话对话组件（components/chat）

`/`、`/sessions/[id]` 与群聊视图复用的对话渲染、输入与状态组件；`tool-use/` 按工具类型分发工具调用卡片。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `session-detail-view.tsx` | 会话详情主视图：持有状态、请求、权限与预览/弹窗逻辑，组合标题栏、对话主区与预览/VNC 面板；错误续跑以所点错误事件 ID 为继续锚点，普通分叉仍以最后一条用户消息为锚点；按 `asset.skill.*` / `asset.library.knowledge.*` 门控技能提炼、初始 `skillIds` 与排队/直发链路 |
| `session-detail-state.ts` | 会话详情展示状态纯函数：标题占位回落、会话状态判定、自动跟随与执行中轮次下标 |
| `session-detail-fallback.tsx` | 会话详情加载中/失败/不存在占位视图 |
| `session-detail-overlays.tsx` | 会话详情预览面板装配（移动端全屏弹窗/桌面分栏）与 VNC、技能提炼弹层 |
| `session-conversation.tsx` | 会话详情对话主区：时间线/输入区子组件与轮次编排纯函数（思考指示器、空态判定与知识库/项目解析） |
| `chat-input.tsx` | 对话输入区：文本输入、附件与本机文件、模型选择、排队/等待状态条，并组合知识库与技能子模块；知识库与技能按 `asset.*` 读写码三态门控 |
| `chat-input-local-scope.tsx` | 输入区本机作用域控制：桌面端探测与目录授权、工作空间/默认权限选择持久化与发送前偏好生成，及对应底部控件 |
| `chat-input-knowledge.tsx` | 输入区知识库挂载：挂载状态乐观更新、启用库恢复与回滚 Hook，及底部知识库下拉与加号菜单入口 |
| `chat-input-skills.tsx` | 输入区技能选择：`/` 候选过滤、已选技能、加号菜单技能分页搜索与竞态保护 Hook，及对应浮层与气泡 |
| `chat-message.tsx` | 单条消息渲染外壳：按时间线项类型分发到助手/用户/错误消息与工具行、步骤块 |
| `assistant-message.tsx` | 助手消息卡片渲染与展示态纯函数（身份归一、失败文案回落、模型徽标与技能提炼入口判定） |
| `user-message.tsx` | 用户消息气泡：正文、已用技能标记与悬停操作条 |
| `error-message.tsx` | 错误消息分支：错误卡片优先判定、结构化错误气泡与技术详情折叠 |
| `message-footer.tsx` | 消息底部操作条与时间/徽标格式化，含复制成功 1500ms 复位 |
| `thought-block.tsx` / `plan-panel.tsx` / `process-group.tsx` | 思考过程折叠、计划步骤进度、工具调用过程分组 |
| `ask-user-card.tsx` | 向用户提问卡片（`ASK_USER_OPTIONS_ENABLED` 开启时展示候选答案，保留自定义输入） |
| `error-card.tsx` / `completion-check.tsx` / `delivery-evidence-card.tsx` | 失败卡片、完成核对提示、交付凭据摘要卡 |
| `model-picker.tsx` | 聊天模型选择器（`MODEL_CHAT_SELECTOR_ENABLED` 控制；收藏分组置顶；按 `credit_multiplier` 显示「免费」或「倍率x{值}」） |
| `extract-skill-dialog.tsx` | 技能提炼弹窗（按技能读写码门控） |
| `group-collaboration-panel.tsx` / `worker-panel.tsx` / `parallel-dispatch-bar.tsx` | 群 Bot 协作状态、Worker 子任务列表与并行派活入口 |
| `queue-status-bar.tsx` / `queued-send-list.tsx` / `wait-status-bar.tsx` | 同会话排队位次、排队发送列表与等待/异步任务状态条 |
| `attachments-message.tsx` / `uploaded-files-message.tsx` / `local-files-message.tsx` | 附件、上传文件与本机文件消息卡片 |
| `chat-header.tsx` / `suggested-questions.tsx` / `collapsible-block.tsx` | 会话顶部栏、推荐问题、通用折叠块 |
| `tool-use/` | 按工具类型分发的工具调用卡片（shell / file / browser / search / deep_research / knowledge / mcp / a2a / message 等），见 [tool-use/README.md](./tool-use/README.md) |
| `chat-input.test.tsx` / `chat-message.test.tsx` / `chat-message-step.test.tsx` | 输入区三态门控、消息渲染与消息步骤折叠断言 |
| `chat-input-local-scope.test.tsx` / `session-conversation.test.ts` / `assistant-message.test.tsx` | 本机作用域恢复与持久化、时间线编排纯函数、助手消息展示态与渲染断言 |
| `session-detail-state.test.ts` / `session-detail-fallback.test.tsx` / `session-detail-overlays.test.tsx` | 标题回落与状态纯函数、加载/失败/空态占位、预览与弹层装配断言 |
| `ask-user-card.test.tsx` / `collapsible-block.test.tsx` / `model-picker.test.tsx` | 提问候选卡片、折叠块与模型选择器断言 |

## 对话内知识库与技能权限门控

任务对话输入区（`chat-input.tsx`）与 `session-detail-view.tsx` 按 `asset.*` 读写码三态门控：

- 知识库：`asset.library.knowledge.read` 控制挂载入口与列表加载（无读码时不展示入口、不请求 `knowledgeApi.listKnowledgeBases`）；`asset.library.knowledge.write` 控制挂载/取消挂载与「恢复全部启用知识库」（仅读码时复选项禁用、恢复入口隐藏，不调用会话知识库更新接口）。新建任务页（`app/page.tsx`）预选知识库挂载同样仅在写码可用时提交。
- 技能：`asset.skill.read` 控制加号菜单技能入口、`/` 技能候选与列表加载（无读码时不请求 `skillCenterApi.listSkills`）；`asset.skill.write` 控制选择/移除本轮技能、技能提炼（`ExtractSkillDialog`）与发送时携带 `skillIds`。仅读码时技能列表只读展示且不可选择；读写码齐备才允许在对话中使用或提炼技能。技能读写码未齐备时输入框占位文案去掉「（输入 / 选择技能）」提示。

## 依赖边界

- 数据经 `@/lib/api/*`、`@/hooks/*`、`@/providers/*`，组件内不直接拼请求 URL。
- 权限门控统一经 `@/hooks/use-asset-permission`（内部调用 `useAuth().can`）与 `@/components/asset-permission-gate`，仅做 UI 显隐与请求抑制。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/chat
pnpm exec tsc --noEmit
pnpm lint:i18n
```
