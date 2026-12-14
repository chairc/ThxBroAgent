# infrastructure/storage

Redis/Postgres 客户端、分布式锁/信号量、缓存与句柄注册表。

## 目录结构

```text
storage/
├── __init__.py  # 包入口
├── async_handle_registry.py  # E3异步工具句柄注册表(Redis): task_id→session_id 绑定与原子认领
├── authz_snapshot_cache.py  # 授权权限快照Redis缓存(按authz_version版本化,TTL 30s,异常回源)
├── context_spill_registry.py  # E4 溢出句柄Redis共享登记(跨副本召回兜底)
├── distributed_lock.py  # 并发优化: 基于Redis SET NX EX的分布式会话锁
├── distributed_semaphore.py  # T5.1 跨worker分布式信号量(基于Redis ZSet + Lua原子操作)
├── idempotent_tool_registry.py  # 幂等工具调用去重注册表 - 防止LLM在会话中重复发起相同参数的幂等写操作
├── mcp_runtime_version.py  # MCP运行时配置版本号(AgentService单例白名单热更新)
├── postgres.py  # Postgres 客户端单例。
├── pubsub_pool.py  # 会话列表SSE订阅多路复用池(T1.1, 1000人并发方案)
├── redis.py  # Redis 客户端单例。
├── redis_challenge_store.py  # 注册/恢复验证码摘要、冷却及原子一次性验证。
├── redis_task_change_bus.py  # 任务排程变更事件总线的Redis Pub/Sub实现
├── sandbox_ttl_manager.py  # 并发优化: 基于Redis Sorted Set的沙箱TTL延迟任务管理器
├── search_cache.py  # 搜索结果Redis缓存 - 基于RedisClient实现查询结果缓存，避免相同query重复调用搜索引擎。
├── session_list_cache.py  # 会话列表Redis缓存(T1.2, 1000人并发方案)
├── session_prompt_cache.py  # 会话级提示词Redis缓存 - 按session_id隔离,持久化提示词片段到Redis,降低token消耗
├── tool_cache.py  # 工具结果Redis缓存 - 工具结果缓存:对幂等工具调用结果做短期缓存,避免重复调用开销。
└── user_tool_config_cache.py  # 用户级MCP/A2A工具配置缓存失效(统一入口)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `async_handle_registry.py` | E3异步工具句柄注册表(Redis): task_id→session_id 绑定与原子认领 |
| `authz_snapshot_cache.py` | 授权权限快照Redis缓存：键 `authz:v1:{user_id}:v{version}:{scope}:{org_id|none}`，TTL 30 秒；Redis 异常按未命中回源数据库；按 hit/miss/读写异常上报 `authz_snapshot_cache_total` |
| `context_spill_registry.py` | E4 溢出句柄Redis共享登记(跨副本召回兜底) |
| `distributed_lock.py` | 并发优化: 基于Redis SET NX EX的分布式会话锁 |
| `distributed_semaphore.py` | T5.1 跨worker分布式信号量(基于Redis ZSet + Lua原子操作) |
| `idempotent_tool_registry.py` | 幂等工具调用去重注册表 - 防止LLM在会话中重复发起相同参数的幂等写操作 |
| `mcp_runtime_version.py` | MCP运行时配置版本号(AgentService单例白名单热更新) |
| `postgres.py` | Postgres 客户端单例。 |
| `pubsub_pool.py` | 会话列表SSE订阅多路复用池(T1.1, 1000人并发方案) |
| `redis.py` | Redis 客户端单例。 |
| `redis_challenge_store.py` | 验证挑战 Redis 存储，使用 Lua 原子执行冷却、错误次数与一次性消费。 |
| `redis_task_change_bus.py` | 任务排程变更事件总线的Redis Pub/Sub实现 |
| `sandbox_ttl_manager.py` | 并发优化: 基于Redis Sorted Set的沙箱TTL延迟任务管理器 |
| `search_cache.py` | 搜索结果Redis缓存 - 基于RedisClient实现查询结果缓存，避免相同query重复调用搜索引擎。 |
| `session_list_cache.py` | 会话列表Redis缓存(T1.2, 1000人并发方案) |
| `session_prompt_cache.py` | 会话级提示词Redis缓存 - 按session_id隔离,持久化提示词片段到Redis,降低token消耗 |
| `tool_cache.py` | 工具结果Redis缓存 - 工具结果缓存:对幂等工具调用结果做短期缓存,避免重复调用开销。 |
| `user_tool_config_cache.py` | 用户级MCP/A2A工具配置缓存失效(统一入口) |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)

`postgres.py` 为 UoW 装配 `redis.py` 中的 RedisDeletedSessionAssets。只持久化待清理的文件 ID 集合，依赖 Redis 持久化，不应淘汰该键。
