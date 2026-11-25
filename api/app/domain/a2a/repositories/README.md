# domain/a2a/repositories

A2A 入站与服务配置仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── a2a_inbound_repository.py  # A2A 入站仓库协议（U5）
└── a2a_server_repository.py  # A2A 服务配置仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a_inbound_repository.py` | A2A 入站仓库协议（U5） |
| `a2a_server_repository.py` | A2A 服务配置仓储端口。 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/a2a/README.md](../README.md)
