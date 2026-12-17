# app_config 持久化测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_llm_model_repository.py` | `llm_models` 仓储读写、密钥加密字段与默认模型约束 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/app_config -q
```
