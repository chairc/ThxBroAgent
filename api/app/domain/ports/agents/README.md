# Agent 工具能力端口（`app/domain/ports/agents`）

Agent 工具（知识库、跨会话召回、技能沉淀、用户长期记忆）所需外部能力的契约。
工具层只依赖本包 Protocol，具体实现由应用层服务提供、由组合根在创建工具时注入。

## 目录结构

```
agents/
├── drive.py           # DriveAgentPort
├── knowledge.py       # KnowledgeRetriever
├── session_recall.py  # SessionRecaller、SessionRecallHitView
├── skill_catalog.py   # SkillCatalog
└── user_memory.py     # UserMemoryStore、UserMemoryView
```

## 模块职责

| 模块 | 契约 | 消费方 |
| --- | --- | --- |
| `drive.py` | `DriveAgentPort` | `domain/agents/tools/drive.py` |
| `knowledge.py` | `KnowledgeRetriever` | `domain/agents/tools/knowledge.py` |
| `session_recall.py` | `SessionRecaller`（支持当前会话与分支家族隔离参数）、`SessionRecallHitView` | `domain/agents/tools/session_recall.py` |
| `skill_catalog.py` | `SkillCatalog` | `domain/agents/tools/skill_authoring.py` |
| `user_memory.py` | `UserMemoryStore`、`UserMemoryView` | `domain/agents/tools/user_memory.py` |

## 约束

- 端口只定义契约，禁止 IO、读配置、建立连接或依赖 `application` / `infrastructure`。
- 返回值只用领域模型或本包内的结构化视图 Protocol，不得引用应用层类型。
- 应用层现有服务类天然满足结构化子类型，注入点无需改动其签名。
