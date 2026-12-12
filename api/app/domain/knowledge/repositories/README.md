# domain/knowledge/repositories

知识库仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── knowledge_repository.py  # 知识库仓储协议定义
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `knowledge_repository.py` | 知识库仓储协议定义 |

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
- 上层包：[domain/knowledge/README.md](../README.md)

`knowledge_repository.py` 提供父块快照同步端口。
