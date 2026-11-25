# domain/knowledge/models

知识库/文档/分块领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── knowledge.py  # 知识库领域模型: 用户私有文档知识库(分块+FTS检索)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `knowledge.py` | 知识库领域模型: 用户私有文档知识库(分块+FTS检索) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/knowledge/README.md](../README.md)
