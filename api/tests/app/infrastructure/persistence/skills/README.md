# 技能持久化测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_skill_description_length.py` | 技能描述长度约束与迁移一致性 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/skills -q
```
