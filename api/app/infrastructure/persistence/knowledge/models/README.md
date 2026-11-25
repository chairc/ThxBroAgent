# infrastructure/persistence/knowledge/models

知识库 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── knowledge.py  # 知识库ORM模型(知识库/文档/分块三表)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `knowledge.py` | 知识库ORM模型(知识库/文档/分块三表) |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/knowledge/README.md](../README.md)
