# infrastructure/persistence/drive/models

文件库 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── drive.py     # 七张文件库表的 ORM 映射与领域转换
```

## 模块与入口

| 文件 | 主要类 | 数据表 |
| --- | --- | --- |
| `drive.py` | `DriveEntryModel` | `drive_entries` |
| `drive.py` | `DriveContentModel` | `drive_contents`（含 FTS `search_vector` 与 GIN 索引） |
| `drive.py` | `DriveShareModel` | `drive_shares` |
| `drive.py` | `DriveShareLinkModel` | `drive_share_links` |
| `drive.py` | `DriveFavoriteModel` | `drive_favorites` |
| `drive.py` | `DriveUsageModel` / `DriveQuotaModel` | `drive_usage` / `drive_user_quotas` |

## 约束要点

- `drive_entries` 同父目录名称唯一；根目录使用 `parent_id IS NULL` 的部分唯一索引。
- `parent_id` 与 `file_id` 外键均为 `ON DELETE CASCADE`。
- `drive_contents.search_vector` 由仓储以参数化 `to_tsvector('simple', tokens)` 写入。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/drive -q
```

## 相关

- 上层包：[drive/README.md](../README.md)
