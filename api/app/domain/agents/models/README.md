# domain/agents/models

工具结果、检索、深度研究与审计留痕模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── research.py  # 深度研究数据模型 - 洞察/上下文/总结，供DeepResearchTool使用
├── search.py  # 检索结果领域模型。
├── tool_audit.py  # Q3工具治理: 工具调用审计留痕领域模型
└── tool_result.py  # 工具执行结果模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `research.py` | 深度研究数据模型 - 洞察/上下文/总结，供DeepResearchTool使用 |
| `search.py` | 检索结果领域模型。 |
| `tool_audit.py` | Q3工具治理: 工具调用审计留痕领域模型 |
| `tool_result.py` | 工具执行结果模型 |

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
