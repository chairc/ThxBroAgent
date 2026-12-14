# domain/ports/storage

存储类端口：对象存储、缓存、幂等/溢出注册表、UoW。

## 目录结构

```text
storage/
├── __init__.py  # 包入口
├── authz_snapshot_cache.py  # 授权权限快照缓存端口（按用户 + 授权版本 + 作用域）。
├── context_spill_registry.py  # 会话上下文溢出注册表端口。
├── file_storage.py  # 对象存储端口。
├── idempotent_tool_registry.py  # 幂等工具调用去重注册表端口。
├── quota.py  # 云空间配额与用量端口（知识库等跨域写入校验/累加）。
├── session_prompt_cache.py  # 会话级提示词缓存端口（MCP/Skills/A2A 提示词 L1 内存 + L2 Redis 持久化）。
├── tool_cache.py  # 工具结果缓存端口（幂等工具结果去重）。
└── uow.py  # Unit of Work 端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `authz_snapshot_cache.py` | 授权权限快照缓存端口：按「用户 + 授权版本 + 作用域 + 组织」读取/写入排序后的权限码列表。 |
| `context_spill_registry.py` | 会话上下文溢出注册表端口。 |
| `file_storage.py` | 对象存储端口。 |
| `idempotent_tool_registry.py` | 幂等工具调用去重注册表端口。 |
| `quota.py` | 云空间配额与用量端口（知识库等跨域写入校验/累加）。 |
| `session_prompt_cache.py` | 会话级提示词缓存端口（MCP/Skills/A2A 提示词 L1 内存 + L2 Redis 持久化）。 |
| `tool_cache.py` | 工具结果缓存端口（幂等工具结果去重）。 |
| `uow.py` | Unit of Work 端口，聚合用户、文件库、已验证联系方式与到期清理等事务仓储。 |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/external` 或 `infrastructure/storage`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
