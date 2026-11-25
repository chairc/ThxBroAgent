# domain/ports/llm

LLM、JSON 解析与用量上报端口。

## 目录结构

```text
llm/
├── __init__.py  # 包入口
├── dsml_parser.py  # DeepSeek DSML工具调用标记解析器 — 将泄漏到content的DSML标记转换为标准tool_calls
├── exceptions.py  # LLM 调用异常类型，供重试策略区分可重试与不可重试错误
├── json_parser.py  # JSON 解析端口。
├── llm.py  # LLM 端口。
└── usage.py  # LLM用量上报通道(供应商侧真实usage → 会话指标)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `dsml_parser.py` | DeepSeek DSML工具调用标记解析器 — 将泄漏到content的DSML标记转换为标准tool_calls |
| `exceptions.py` | LLM 调用异常类型，供重试策略区分可重试与不可重试错误 |
| `json_parser.py` | JSON 解析端口。 |
| `llm.py` | LLM 端口。 |
| `usage.py` | LLM用量上报通道(供应商侧真实usage → 会话指标) |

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
