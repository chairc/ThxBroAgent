# domain/ports/search

搜索、正文抓取与结果缓存端口。

## 目录结构

```text
search/
├── __init__.py  # 包入口
├── query_refiner.py  # 搜索查询优化器端口。
├── search.py  # 搜索与正文抓取端口。
└── search_cache.py  # 搜索结果缓存端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `query_refiner.py` | 搜索查询优化器端口。 |
| `search.py` | 搜索与正文抓取端口。 |
| `search_cache.py` | 搜索结果缓存端口。 |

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
