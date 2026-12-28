# infrastructure/external/llm

LLM / Embedding 适配：按厂商分目录（OpenAI 兼容、Anthropic Messages、Google Gemini），
共享 HTTP 骨架、消息编解码与异常类型。

## 目录结构

```text
llm/
├── __init__.py  # 包入口
├── anthropic/
│   ├── __init__.py  # 包入口，导出 AnthropicLLM
│   └── llm.py  # Anthropic Messages 协议适配器
├── gemini/
│   ├── __init__.py  # 包入口，导出 GeminiLLM
│   └── llm.py  # Google Gemini generateContent 协议适配器
├── openai/
│   ├── __init__.py  # 包入口，导出 OpenAILLM
│   ├── llm.py  # OpenAI 兼容适配器组合入口与配置属性
│   ├── invocation.py  # 单次/重试调用与响应解析
│   ├── request.py  # 请求参数、思考/图片兼容和请求体构建
│   ├── stream.py  # 流式调用：参数组装、400 自愈重发、增量解析与异常映射
│   └── support.py  # 参数拒绝特征标记
├── embeddings.py  # 嵌入服务: 将文本转为向量(支持Ollama + 扩展接口)
├── exceptions.py  # LLM 调用异常类型
├── factory.py  # LLM 实例工厂，按 LLMConfig.provider 创建对应的 LLM 实现
├── http_llm_base.py  # HTTP 协议适配器基类(重试/限流/SSE/用量/参数降级)
├── http_message_codec.py  # OpenAI 消息内容解析(文本/图片/工具参数/图片兜底)
└── http_retry.py  # 共享重试状态码、退避策略、看门狗裕量与非流式重试执行器
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `anthropic/llm.py` | Anthropic Messages 消息/工具转换、相邻同角色合并、thinking budget 注入与 400 参数降级、流式增量与用量上报。 |
| `gemini/llm.py` | Gemini contents/functionDeclarations 转换、thought 分片归入推理内容、thinkingConfig 注入与 400 参数降级、SSE 流式与用量上报。 |
| `openai/llm.py` | 实现 `LLM` 端口并组合 OpenAI 适配器职责 |
| `openai/request.py` | 构建请求参数，处理思考参数、图片压缩/降级及网关参数兼容 |
| `openai/invocation.py` | 单次调用与响应解析（重试执行复用 `http_retry.invoke_with_retry`） |
| `openai/stream.py` | 流式调用：参数组装、400 自愈重发（stream_options 优先）、增量解析、TTFT/usage 采集与异常映射 |
| `openai/support.py` | 网关参数拒绝特征标记（reasoning_effort / tool_choice） |
| `embeddings.py` | 嵌入服务: 将文本转为向量(支持Ollama + 扩展接口) |
| `exceptions.py` | LLM 调用异常类型 |
| `factory.py` | 按 `provider` 分派 OpenAI/Anthropic/Gemini 实现。 |
| `http_llm_base.py` | HTTP 适配器公共骨架：httpx 客户端、并发信号量、网络层重试、400 参数降级重发、图片被拒降档/剥离、SSE 解析。 |
| `http_message_codec.py` | OpenAI content 的文本/图片/工具参数解析与图片被拒兜底。 |
| `http_retry.py` | 可重试状态码、502/503 专属退避、看门狗裕量与非流式调用统一重试执行器。 |

## 使用示例

业务与装配层统一走工厂，按 `LLMConfig.provider` 分派，不直接依赖厂商实现：

```python
from app.domain.app_config.models.app_config import LLMConfig, LLMProvider
from app.infrastructure.external.llm.factory import create_llm

llm = create_llm(LLMConfig(
    provider=LLMProvider.OPENAI,  # 或 ANTHROPIC / GEMINI
    base_url="https://api.deepseek.com",
    api_key="sk-...",
    model_name="deepseek-v4-pro",
))

# 异步上下文内调用
message = await llm.invoke([{"role": "user", "content": "ping"}])
async for chunk in llm.astream([{"role": "user", "content": "你好"}]):
    if chunk.delta_content:
        print(chunk.delta_content, end="")
```

测试或基础设施内部需要直接实例化时，从厂商包入口导入：

```python
from app.infrastructure.external.llm.anthropic import AnthropicLLM
from app.infrastructure.external.llm.gemini import GeminiLLM
from app.infrastructure.external.llm.openai import OpenAILLM
```

- 厂商包的 `__init__.py` 是对外稳定入口，不要从 `openai/llm.py`、`anthropic/llm.py` 等内部模块直接 import。
- `http_llm_base.py`、`http_message_codec.py`、`http_retry.py` 仅供本目录内的适配器复用，不属于对外入口。

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。
- 厂商目录只放该协议的转换与参数适配；跨厂商复用的 HTTP 骨架、消息编解码与重试策略留在本目录根部。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
