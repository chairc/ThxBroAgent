# domain/knowledge/text

CJK 分词与关键词提取。

## 目录结构

```text
text/
├── __init__.py  # 包入口
├── cjk_tokenizer.py  # CJK bigram 分词器(纯Python, Hermes libfts5_cjk 思想的等价实现)
└── keywords.py  # 经济模式关键词提取器: 本地分词 + 词频, 零 LLM 调用/零 token 消耗
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `cjk_tokenizer.py` | CJK bigram 分词器(纯Python, Hermes libfts5_cjk 思想的等价实现) |
| `keywords.py` | 经济模式关键词提取器: 本地分词 + 词频, 零 LLM 调用/零 token 消耗 |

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
