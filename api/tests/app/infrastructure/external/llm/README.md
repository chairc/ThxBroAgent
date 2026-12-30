# LLM 适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_anthropic_llm.py` | Anthropic Messages 消息/工具转换、thinking budget 与流式/降级 |
| `test_gemini_llm.py` | Gemini `generateContent` 转换、thought 分片、thinkingConfig 与流式/降级 |
| `test_openai_stream.py` | OpenAI 兼容适配器流式增量、usage/TTFT、`response_format` 策略（含无约束时不下发 null 键）、400 降级优先级、流式生成器早关释放槽位与限流异常映射 |
| `test_llm_retry.py` | 非流式调用统一重试执行器：可重试错误重试、不可重试错误直抛 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/llm -q
```
