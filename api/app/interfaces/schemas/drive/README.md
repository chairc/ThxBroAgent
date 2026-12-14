# interfaces/schemas/drive

文件库请求/响应 DTO。

## 目录结构

```text
drive/
├── __init__.py
└── drive.py  # 文件库条目、列表、新建、更新与用量 Schema
```

## 模块与入口

| 文件 | 主要模型 | 说明 |
| --- | --- | --- |
| `drive.py` | `DriveEntryItem` / `ListDriveEntriesResponse` | 文件库树节点与列表 |
| `drive.py` | `DriveFolderCreateRequest` / `DriveFolderCreateResponse` | 新建文件夹 |
| `drive.py` | `DriveEntryUpdateRequest` | 重命名/移动（显式 `parent_id` 才移动） |
| `drive.py` | `DriveTextFileCreateRequest` / `DriveContentResponse` / `DriveContentSaveRequest` | 文本文件新建、读取与乐观锁保存 |
| `drive.py` | `DriveAttachmentItem` | 加入对话的文件快照 |
| `drive.py` | `DriveSearchResponse` / `DriveFavoriteRequest` | 搜索与收藏 |
| `drive.py` | `DriveAgentGrantRequest` | Agent 协同写入授权 |
| `drive.py` | `DriveShareItem` / `ListDriveSharesResponse` / `DriveShareCreateRequest` | 站内共享 |
| `drive.py` | `DriveShareLinkCreateRequest` / `DriveShareLinkItem` / `ListDriveShareLinksResponse` | 外链管理 |
| `drive.py` | `DrivePublicMetaResponse` | 外链公开元信息（不含归属与内部路径） |
| `drive.py` | `DriveUsageResponse` | 云空间用量与配额 |

## 依赖与边界

- 只定义 DTO，不包含 IO、业务决策或数据库访问。
- 新增字段必须可选且有默认值，保持契约只增不改。

## 相关

- 上层包：[interfaces/schemas/README.md](../README.md)
