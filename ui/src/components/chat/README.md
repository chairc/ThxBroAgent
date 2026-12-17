# ui/src/components/chat

`session-detail-view.tsx` 将所点错误的事件 ID 作为继续锚点，普通分叉仍使用最后一条用户消息。

错误续跑使用具名回调传递所选事件锚点，普通分叉仍以最后一条用户消息为锚点。

## 对话内知识库与技能权限门控

任务对话输入区（`chat-input.tsx`）与 `session-detail-view.tsx` 按 `asset.*` 读写码三态门控：

- 知识库：`asset.library.knowledge.read` 控制挂载入口与列表加载（无读码时不展示入口、不请求 `knowledgeApi.listKnowledgeBases`）；`asset.library.knowledge.write` 控制挂载/取消挂载与「恢复全部启用知识库」（仅读码时复选项禁用、恢复入口隐藏，不调用会话知识库更新接口）。新建任务页（`app/page.tsx`）预选知识库挂载同样仅在写码可用时提交。
- 技能：`asset.skill.read` 控制加号菜单技能入口、`/` 技能候选与列表加载（无读码时不请求 `skillCenterApi.listSkills`）；`asset.skill.write` 控制选择/移除本轮技能、技能提炼（`ExtractSkillDialog`）与发送时携带 `skillIds`。仅读码时技能列表只读展示且不可选择；读写码齐备才允许在对话中使用或提炼技能。技能读写码未齐备时输入框占位文案去掉「（输入 / 选择技能）」提示。
