# domain/drive/services

文件库领域服务。

## 目录结构

```text
services/
├── __init__.py       # 包入口
├── permissions.py    # 权限解析纯规则
└── write_grants.py   # Agent 协同写入授权(Redis, 会话+文件维度)
```

## 模块与入口

| 文件 | 主要函数 | 说明 |
| --- | --- | --- |
| `permissions.py` | `resolve_permission` / `has_permission` | 所有者 > 直接共享 > 祖先继承的有效权限解析 |
| `permissions.py` | `can_write` / `is_owner` / `normalize_permission` | 写权限与权限值收敛 |
| `write_grants.py` | `grant_agent_write` / `has_agent_write_grant` / `revoke_agent_write` | 会话级写入授权；Redis 异常默认拒绝 |

## 依赖与边界

- 纯函数、无 IO；继承链由仓储提供，规则只做等级比较。
- 不做数据库访问，不依赖 FastAPI 或基础设施实现。

## 验证

```bash
cd api
python -m pytest tests/app/domain/drive/test_permissions.py -q
```

## 相关

- 上层包：[domain/drive/README.md](../README.md)
