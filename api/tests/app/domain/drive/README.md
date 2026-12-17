# 文件库领域测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_permissions.py` | 文件库权限解析纯规则：所有者 / 直接共享 / 祖先继承与权限等级判定 |

## 验证

```bash
cd api
python -m pytest tests/app/domain/drive -q
```
