# infrastructure/external/llm

LLM / Embedding 适配：OpenAI 兼容、Ollama 与异常类型。

## 目录结构

```text
llm/
├── __init__.py  # 包入口
├── embeddings.py  # 嵌入服务: 将文本转为向量(支持Ollama + 扩展接口)
├── exceptions.py  # LLM 调用异常类型
├── factory.py  # LLM 实例工厂，按 LLMConfig.provider 创建对应的 LLM 实现
├── openai_llm.py  # OpenAI LLM 适配器组合入口与配置属性
├── openai_llm_request.py  # 请求参数、图片兼容和请求体构建
├── openai_llm_invocation.py  # 单次调用、重试与响应解析
├── openai_llm_stream.py  # 流式响应处理
└── openai_llm_support.py  # 重试策略、图片参数和共享常量
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `embeddings.py` | 嵌入服务: 将文本转为向量(支持Ollama + 扩展接口) |
| `exceptions.py` | LLM 调用异常类型 |
| `factory.py` | LLM 实例工厂，按 LLMConfig.provider 创建对应的 LLM 实现 |
| `openai_llm.py` | 实现 `LLM` 端口并组合 OpenAI 适配器职责 |
| `openai_llm_request.py` | 构建请求参数，处理图片压缩/降级及网关参数兼容 |
| `openai_llm_invocation.py` | 单次/重试调用与响应解析 |
| `openai_llm_stream.py` | 流式响应与增量内容转换 |
| `openai_llm_support.py` | 重试退避策略、共享常量和内部辅助函数 |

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
