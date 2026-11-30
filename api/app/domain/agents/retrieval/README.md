# domain/agents/retrieval

查询扩展 → 宽召回 → LLM 重排的共用检索管道。

## 目录结构

```text
retrieval/
├── __init__.py  # 包入口
├── llm_rerank.py  # 检索语义化L3: LLM轻量相关度重排(C3)
├── pipeline.py  # 检索语义化共用管道(C3): L1查询扩展 → L2宽召回 → L3 LLM重排
└── query_expansion.py  # 检索语义化L1: 查询侧同义词/别名词典扩展(C3)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `llm_rerank.py` | 检索语义化L3: LLM轻量相关度重排(C3) |
| `pipeline.py` | 检索语义化共用管道(C3): L1查询扩展 → L2宽召回 → L3 LLM重排 |
| `query_expansion.py` | 检索语义化L1: 查询侧同义词/别名词典扩展(C3) |

> 语言：`llm_rerank.py` 的重排提示词按查询语言选择 `_ZH` / `_EN`；`REPLY_LANGUAGE_MODE=off` 固定中文母版，行为与改造前一致。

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
- 上层包：[domain/agents/README.md](../README.md)
