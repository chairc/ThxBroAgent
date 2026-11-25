# 知识库领域包（`app/domain/knowledge`）

知识库的领域实现：二进制文档文本抽取、文档分块、CJK 分词与关键词提取，以及多种检索策略。位于 `api/app/domain/` 下，仓储实现位于 `infrastructure/persistence/knowledge/`。

## 目录结构

```
knowledge/
├── parsing/       # 文档解析：二进制文本抽取、分块
├── text/          # 文本处理：CJK 分词、关键词提取
├── retrieval/     # 检索策略：关键词 / 向量 / 混合 / 全文
├── models/        # 领域模型：知识库与检索命中
└── repositories/  # 仓储协议：知识库
```

## 模块职责

### parsing

| 模块 | 职责 |
| --- | --- |
| `binary_extractors.py` | Word / Excel / PPT / PDF 文本抽取，含 `MAX_RAW_BYTES` 等上限常量 |
| `chunker.py` | 段落优先 + 尺寸滑窗 + 重叠的文档分块；`preprocess_text`、`truncate_to_tokens` |

### text

| 模块 | 职责 |
| --- | --- |
| `cjk_tokenizer.py` | 纯 Python CJK bigram 分词与 `join_tokens`，供知识库、记忆、会话召回共用 |
| `keywords.py` | 本地分词 + 词频的关键词提取，零 LLM 调用、零 token 消耗 |

### retrieval

| 模块 | 职责 |
| --- | --- |
| `factory.py` | 检索策略工厂与上下文 |
| `keyword_strategy.py` | 关键词检索 |
| `fulltext_strategy.py` | 全文检索 |
| `vector_strategy.py` | 向量检索 |
| `hybrid_strategy.py` | 混合检索（关键词 + 向量，含 CJK 分词） |

### models / repositories

| 模块 | 职责 |
| --- | --- |
| `models/knowledge.py` | 知识库、文档、分块与 `KnowledgeSearchHit` |
| `repositories/knowledge_repository.py` | 知识库持久化端口 |

## 关键链路

```
文档导入
  上传 → parsing/binary_extractors（按扩展名抽取文本）
       → parsing/chunker（分块与重叠）
       → repositories/knowledge_repository（持久化）

检索
  查询 → retrieval/factory（选择策略）
       → keyword / fulltext / vector / hybrid（hybrid 使用 text/cjk_tokenizer）
       → KnowledgeSearchHit
```

## 命名与分层约定

- 包目录使用小写职能名：`parsing`、`text`、`retrieval`、`models`、`repositories`。
- 模块统一 `snake_case`，仅保留 `__init__.py` 作为包声明。
- 全部使用绝对导入（`app.domain.knowledge.<子包>.<模块>`）。
- 文本处理函数保持纯函数、无 IO，便于被多个业务线复用。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增文档格式解析 | `parsing/binary_extractors.py` |
| 新增分块策略 | `parsing/chunker.py` |
| 新增分词或文本归一化 | `text/cjk_tokenizer.py` |
| 新增关键词 / 标签提取 | `text/keywords.py` |
| 新增检索策略 | `retrieval/` 并注册到 `factory.py` |
| 新增知识库数据结构 | `models/knowledge.py` |
| 新增持久化端口 | `repositories/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.knowledge as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("knowledge import ok")
PY
```
