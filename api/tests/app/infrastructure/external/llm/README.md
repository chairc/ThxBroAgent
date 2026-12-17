# LLM 适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_anthropic_llm.py` | Anthropic Messages 消息/工具转换、thinking budget 与流式/降级 |
| `test_gemini_llm.py` | Gemini `generateContent` 转换、thought 分片、thinkingConfig 与流式/降级 |

OpenAI 兼容适配器的行为测试通过 `tests/app/infrastructure/external/` 及上层服务测试覆盖。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/llm -q
```
