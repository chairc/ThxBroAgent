# domain/drive/models

文件库领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── drive.py     # 树节点、正文、共享、外链、收藏、用量与配额模型
```

## 模块与入口

| 文件 | 主要类 / 常量 | 说明 |
| --- | --- | --- |
| `drive.py` | `DriveEntry` / `DriveContent` / `DriveShare` / `DriveShareLink` | 文件库核心模型 |
| `drive.py` | `DriveFavorite` / `DriveUsage` / `DriveQuota` | 收藏、用量与配额模型 |
| `drive.py` | `ENTRY_TYPE_*` / `CONTENT_KIND_*` / `PERMISSION_*` | 类型与权限常量 |

## 依赖与边界

- 仅依赖标准库与 Pydantic，不依赖 ORM、FastAPI 或基础设施实现。
- 时间字段统一为 naive datetime，与数据库列类型对齐。

## 验证

```bash
cd api
python -m pytest tests/app/domain/drive -q
```

## 相关

- 上层包：[domain/drive/README.md](../README.md)
