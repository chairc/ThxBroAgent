# infrastructure/external/search

搜索与正文抓取适配：SearXNG、DeepSeek、降级策略。

## 目录结构

```text
search/
├── __init__.py  # 包入口
├── content_fetcher.py  # 网页正文抓取器 - httpx异步抓取 + BeautifulSoup去脚本样式 + 截断 + 重试 + 并发限流
├── deepseek_search.py  # DeepSeek原生搜索/抓取适配器 - 官方 Search/Fetch API(2026-11 CB轮)
├── fallback_search.py  # 搜索引擎降级策略 - 主引擎失败时自动切换备用引擎(通用装饰器,与具体引擎解耦)
└── searxng_search.py  # SearXNG元搜索引擎适配器 - 聚合Google/Bing/DuckDuckGo等多引擎结果
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `content_fetcher.py` | 网页正文抓取器 - httpx异步抓取 + BeautifulSoup去脚本样式 + 截断 + 重试 + 并发限流 |
| `deepseek_search.py` | DeepSeek原生搜索/抓取适配器 - 官方 Search/Fetch API(2026-11 CB轮) |
| `fallback_search.py` | 搜索引擎降级策略 - 主引擎失败时自动切换备用引擎(通用装饰器,与具体引擎解耦) |
| `searxng_search.py` | SearXNG元搜索引擎适配器 - 聚合Google/Bing/DuckDuckGo等多引擎结果 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
