# infrastructure/persistence/drive/repositories

文件库仓储实现。

## 目录结构

```text
repositories/
├── __init__.py                  # 包入口
└── db_drive_repository.py       # DBDriveRepository
```

## 模块与入口

| 文件 | 主要类 | 说明 |
| --- | --- | --- |
| `db_drive_repository.py` | `DBDriveRepository` | 树节点、正文 FTS、共享继承、外链、收藏、用量与配额 |

## 实现要点

- 祖先/后代遍历使用递归 CTE，权限继承按祖先共享取最高等级。
- `list_file_ids` 按子树收集 `file_id`，供应用层删除对象与 `files` 记录。
- `_shared_tree_cte` 以“直接共享 + 后代继承”构建递归 CTE，供共享列表与权限内搜索使用。
- 搜索在 SQL 层合并名称模糊匹配与正文 FTS，并内联所有者/共享范围过滤。
- 用量更新使用 `drive_usage` 行锁与 `GREATEST` 原子累加，避免并发超卖。
- 正文索引复用应用层产出的 CJK 词元文本，不在仓储内部分词。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/drive -q
```

## 相关

- 上层包：[drive/README.md](../README.md)
