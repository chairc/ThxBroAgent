# 文件库应用层测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_service.py` | 文件库目录/文件、正文读写、共享/外链、收藏、配额与 Agent 授权用例编排；覆盖越权/路径校验/对象删除失败继续回收/限流降级/分页边界 |

## 验证

```bash
cd api
python -m pytest tests/app/application/drive -q
```
