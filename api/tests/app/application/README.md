# api/tests/app/application

应用层用例测试，按业务域分子目录，覆盖编排逻辑、权限与降级路径。

## 目录内容

| 路径 | 覆盖内容 |
| --- | --- |
| `a2a/` | A2A 入站服务：Agent Card、凭证管理、来源认证、幂等提交、执行状态迁移与失败回执、限流降级 |
| `admin/` | 管理端用户/组织/角色/权限/系统设置测试；`settings/` 覆盖 SMTP 配置保护 |
| `agents/` | Agent 会话准入、错误续跑锚点、模型视觉降级、轮次模型注入与审计、个性化接线 |
| `app_config/` | 模型目录、Base URL 守卫、模型巡检、配额与用量聚合 |
| `bots/` | Bot 注册表与群管理服务 |
| `drive/` | 文件库服务（目录/正文/共享/外链/收藏/配额） |
| `files/` | 文件服务 URL 处理 |
| `identity/` | OIDC/第三方/注册/注销/清理/权限快照/访问摘要/个性化/令牌 |
| `knowledge/` | 知识库配额集成 |
| `sessions/` | 会话分支创建与跨会话召回的分支家族严格隔离 |
| `skills/` | 个人技能目录创建与编辑 |
| `test_knowledge_index.py` | 向量输入、分块编辑与重排开关行为 |
| `test_project_assignment.py` | 移动、重命名和删除只开启一个工作单元 |
| `test_schedule_reconcile.py` | 双副本、重启、跨日、旧回调、漏跑、手动触发与清空回读、无效输入保护旧值、Cron 启用 |
| `test_scheduled_task_updates.py` | 定时任务字段更新合并：直接字段、静默时段/CIDR/MCP 配置规范化、事件类型收敛、webhook 密钥补齐与 direct session 规则 |
| `test_skill_catalog_draft.py` | 对话提炼拆分：回答不足拒绝、LLM 不可用降级模板、同名冲突告警、LLM 不可提炼报错与草稿归一化 |
| `test_execution_result.py` | 等待、最终消息、失败、取消和租约释放 |

## 验证方式

```bash
cd api
python -m pytest tests/app/application -q
```
