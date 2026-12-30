# interfaces/http/sessions

会话路由：CRUD/聊天 SSE/文件/Shell/VNC/排队/任务账本。

## 目录结构

```text
sessions/
├── __init__.py  # 包入口
├── _session_common.py  # 会话路由共享模块(路由拆分)
├── chat_routes.py  # 会话聊天路由 - SSE流式聊天与断连恢复
├── session_file_routes.py  # 会话文件路由 - 文件列表与文件内容读取
├── session_queue_routes.py  # 会话排队执行接口(P1-3)
├── session_routes.py  # 会话路由 - CRUD(创建/列表/详情/删除/停止/未读清除/列表SSE)
├── session_shell_routes.py  # 会话Shell路由 - Shell输出读取
├── session_vnc_routes.py  # 会话VNC路由 - WebSocket代理
└── task_routes.py  # 任务账本路由(只读): 跨会话聚合进行中任务、最近完成与工作产物
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `_session_common.py` | 会话路由共享模块(路由拆分)：会话归属校验与 SSE 间隔常量；跨用户只读放行超管与平台管理员，平台管理员不可读取超管属主会话 |
| `chat_routes.py` | 会话聊天路由 - SSE流式聊天与断连恢复 |
| `session_file_routes.py` | 会话文件路由 - 文件列表与文件内容读取 |
| `session_queue_routes.py` | 会话排队执行接口(P1-3) |
| `session_routes.py` | 会话路由 - CRUD(创建/列表/详情/删除/停止/未读清除/列表SSE) |
| `session_shell_routes.py` | 会话Shell路由 - Shell输出读取 |
| `session_vnc_routes.py` | 会话VNC路由 - WebSocket代理 |
| `task_routes.py` | 任务账本路由(只读): 跨会话聚合进行中任务、最近完成与工作产物 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务或 `bootstrap/wiring` 装配入口注入。
- `session_routes.py` 的详情/删除等非对话端点不强制依赖 AgentService：未配置可用模型时降级跳过本地作用域回填与运行期缓存清理，页面仍可查看；仅对话（chat/stop）需要模型。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
