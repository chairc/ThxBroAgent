# domain/knowledge/retrieval

FTS/向量/混合检索策略与工厂。

## 目录结构

```text
retrieval/
├── __init__.py  # 包入口
├── factory.py  # 检索策略工厂: 根据知识库配置创建对应的检索策略
├── fulltext_strategy.py  # 纯PG FTS检索策略: 不使用CJK bigram分词, 依赖PG自带的parser
├── hybrid_strategy.py  # 混合检索策略: FTS关键词 + 向量语义 + RRF融合排序
├── keyword_strategy.py  # 关键词检索策略(FTS): 兼容既有CJK bigram分词实现
└── vector_strategy.py  # 向量语义检索策略: 使用pgvector + 嵌入模型做语义检索
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `factory.py` | 检索策略工厂: 根据知识库配置创建对应的检索策略 |
| `fulltext_strategy.py` | 纯PG FTS检索策略: 不使用CJK bigram分词, 依赖PG自带的parser |
| `hybrid_strategy.py` | 混合检索策略: FTS关键词 + 向量语义 + RRF融合排序 |
| `keyword_strategy.py` | 关键词检索策略(FTS): 兼容既有CJK bigram分词实现 |
| `vector_strategy.py` | 向量语义检索策略: 使用pgvector + 嵌入模型做语义检索 |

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
