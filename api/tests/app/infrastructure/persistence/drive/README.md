# 文件库持久化测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_drive_models.py` | 文件库 ORM 模型、约束与默认值 |
| `test_drive_search_sql.py` | 文件库搜索 SQL 与权限过滤语句构造 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/drive -q
```
