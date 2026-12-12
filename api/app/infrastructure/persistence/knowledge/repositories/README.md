# infrastructure/persistence/knowledge/repositories

知识库仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── db_knowledge_repository.py  # 基于Postgres的知识库仓储实现(含FTS检索)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_knowledge_repository.py` | 基于Postgres的知识库仓储实现(含FTS检索) |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；SQL 与事务在本层收口。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/knowledge/README.md](../README.md)

`db_knowledge_repository.py` 绑定浮点数组，过滤维数不符的行，零范数按零分处理。
