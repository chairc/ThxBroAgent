# LLM Anthropic 适配器

Anthropic Messages 协议的 LLM 端口实现，包入口导出 `AnthropicLLM`。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包入口，导出 `AnthropicLLM` |
| `llm.py` | Anthropic Messages 消息/工具转换、相邻同角色合并、thinking budget 注入与 400 参数降级、流式增量与用量上报 |

## 依赖边界

- 依赖 `app.domain.ports.llm` 契约与上级 `external/llm` 的共享 HTTP 骨架（`http_llm_base.py` / `http_message_codec.py` / `http_retry.py`）。
- 由 `external/llm/factory.py` 按 `LLMConfig.provider` 装配，业务层不直接引用本包内部模块，统一从包入口导入。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external -q
```
