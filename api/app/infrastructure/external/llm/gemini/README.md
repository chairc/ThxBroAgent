# LLM Gemini 适配器

Google Gemini `generateContent` 协议的 LLM 端口实现，包入口导出 `GeminiLLM`。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包入口，导出 `GeminiLLM` |
| `llm.py` | Gemini `contents` / `functionDeclarations` 转换、thought 分片归入推理内容、`thinkingConfig` 注入与 400 参数降级、SSE 流式与用量上报 |

## 依赖边界

- 依赖 `app.domain.ports.llm` 契约与上级 `external/llm` 的共享 HTTP 骨架。
- 由 `external/llm/factory.py` 按 `LLMConfig.provider` 装配，业务层不直接引用本包内部模块。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external -q
```
