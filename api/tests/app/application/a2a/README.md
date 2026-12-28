# A2A 入站应用层测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_a2a_inbound_service.py` | Agent Card 生成、凭证签发/吊销/权限、来源认证（Bearer/HMAC/吊销/越权）、幂等重放与并发上限、任务状态迁移与失败回执、限流与本地降级 |

## 验证

```bash
cd api
python -m pytest tests/app/application/a2a -q
```
