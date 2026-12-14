# 文件库领域包（`app/domain/drive`）

资料库中文件库的领域实现：树节点、文本正文、站内共享、外链、收藏与配额用量的模型、仓储端口和权限规则。位于 `api/app/domain/` 下，仓储实现位于 `infrastructure/persistence/drive/`。

## 目录结构

```text
drive/
├── models/        # 领域模型：树节点、正文、共享、外链、收藏、用量与配额
├── repositories/  # 仓储端口：文件库持久化边界
└── services/      # 领域服务：权限解析纯规则
```

## 模块职责

| 模块 | 职责 |
| --- | --- |
| `models/drive.py` | `DriveEntry` / `DriveContent` / `DriveShare` / `DriveShareLink` / `DriveFavorite` / `DriveUsage` / `DriveQuota` 与类型常量 |
| `repositories/drive_repository.py` | 文件库仓储协议（树、正文、共享、外链、收藏、用量与配额） |
| `services/permissions.py` | 所有者 > 直接共享 > 祖先继承的权限解析与等级判断 |

## 关键规则

- 文件夹与文件共用 `drive_entries`，`parent_id` 构成无限层级树。
- 二进制文件通过 `file_id` 复用既有 `files` 表与对象存储，不重复存对象。
- 文本正文与检索词元存 `drive_contents`；FTS 索引复用 knowledge 的 CJK 分词。
- 权限只在本包内做纯规则判断，继承链由仓储通过递归 CTE 提供。

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest tests/app/domain/drive -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[domain/README.md](../README.md)
