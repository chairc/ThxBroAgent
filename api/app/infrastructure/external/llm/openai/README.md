# LLM OpenAI 兼容适配器

OpenAI 兼容协议的 LLM 端口实现，包入口导出 `OpenAILLM`；同时也作为其他兼容网关的主适配器。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包入口，导出 `OpenAILLM` |
| `llm.py` | 组合各子模块职责并暴露配置属性（`LLM` 端口实现入口） |
| `request.py` | 请求参数构建：思考参数、图片压缩/降级、空值参数裁剪（`response_format` 为 None 不下发）与网关参数兼容 |
| `invocation.py` | 单次调用与响应解析（重试复用共享执行器） |
| `stream.py` | 流式参数组装、400 自愈重发、增量内容解析与异常映射 |
| `support.py` | 网关参数拒绝特征标记（`reasoning_effort` / `tool_choice`） |

## 依赖边界

- 依赖 `app.domain.ports.llm` 契约与上级 `external/llm` 的共享 HTTP 骨架。
- 由 `external/llm/factory.py` 按 `LLMConfig.provider` 装配；外部只从包入口导入。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external -q
```
