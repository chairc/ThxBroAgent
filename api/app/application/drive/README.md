# application/drive

文件库用例编排：树节点创建、查询、重命名、移动、级联删除、上传下载、文本编辑、加入对话快照、共享、外链、搜索、收藏与云空间用量读取。

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
drive/
├── __init__.py
├── service.py                 # 服务门面（组合各职责 Mixin，兼容再导出辅助函数）
└── library/
    ├── __init__.py
    ├── normalization.py       # 共享常量与纯函数（名称/正文类型/UTC 归一）
    ├── access.py              # 节点加载、权限解析、父目录/所有者校验、配额校验与快照辅助
    ├── entries.py             # 节点列表/检索/上传/新建/重命名移动/删除/收藏
    ├── content.py             # 文本正文读写、附件快照、下载与直链
    ├── sharing.py             # Agent 写授权、站内共享、外链与公开下载限流
    └── quota.py               # 用量/配额查询、跨域写入口、重算与管理端分页
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `DriveService` | 文件库服务门面，保留原导入路径与签名 |
| `library/entries.py` | `DriveEntriesMixin` | 文件库树节点生命周期、上传下载与搜索收藏 |
| `library/content.py` | `DriveContentMixin` | 文本编辑、快照与下载 |
| `library/sharing.py` | `DriveSharingMixin` | 共享、外链与 Agent 写授权 |
| `library/quota.py` | `DriveQuotaMixin` | 云空间用量与配额管理 |
| `library/access.py` | `DriveAccessMixin` | 内部权限与配额辅助（不直接对外） |
| `library/normalization.py` | `normalize_entry_name` / `resolve_content_kind` / `normalize_utc` | 名称校验、正文类型判断与乐观锁时间归一（经 `service.py` 再导出） |

## 上传与下载

- 上传复用 `FileStorage.upload_file` 写入既有 `files` 表与对象存储，再登记 `drive_entries`。
- 文本类文件与 PDF/DOCX/XLSX/PPTX 通过 `binary_extractors.extract_text` 建立全文检索内容；抽取失败只降级索引状态，不阻断上传。
- 删除节点时先按子树收集 `file_id`，删除对象与 `files` 记录；对象删除失败记录日志，交由孤儿资产清理兜底。

## 文本编辑与加入对话

- 新建/保存只允许 Markdown/HTML/TXT；保存使用 `base_updated_at` 乐观锁，冲突返回 409。
- 文本正文存 `drive_contents`，保存后重建 FTS 索引并清空旧快照指针。
- `ensure_attachment` 在“加入对话”时按当前正文生成文件快照，写回 `file_id` 且不推进 `updated_at`；下载文本文件时同样按需生成。
- `grant_agent_write` 先校验 `editor` 权限，再写入 Redis 会话级写入授权（30 分钟）；Redis 异常时拒绝授权。

## 共享、外链、搜索与收藏

- 站内共享 `viewer` / `editor`，文件夹共享按祖先继承；仅所有者可增删共享。
- 外链仅单文件只读，支持有效期与密码哈希；公开访问按令牌+IP 限流，Redis 异常时降级放行。
- 搜索在 SQL 层按“所有者 + 共享树”过滤，名称模糊匹配与正文 FTS 合并排序。
- 收藏按用户维度记录，支持收藏他人共享给的文件。

## 云空间配额

- 单用户配额优先取 `drive_user_quotas`，否则回退 `library_config.default_quota_bytes`（0=不限）。
- `ensure_capacity` / `add_usage` 供知识库等跨域写入调用；`LIBRARY_QUOTA_ENFORCE_ENABLED` 关闭时只计量不阻断。
- `recompute_usage` 按文件库节点 + 知识库原文 UTF-8 字节重算；管理端可单用户重算与设置配额。
- 管理端用户配额列表提供 `list_user_quotas`（按 `limit` 截断，兼容旧调用）与 `list_user_quotas_page`（返回当前页与总数，供后台分页）。
- JSON 与文件快照不计入额外配额，避免正文重复计量。

## 依赖

- 跨业务域：`errors`、`core.i18n`
- 领域层：`domain/drive`、`domain/ports/storage/uow.py`
- 基础设施：无（经 UoW 端口）
- 核心配置：无

## 使用方

`app/bootstrap/wiring/drive.py`、`app/interfaces/http/drive/drive_routes.py`

## 扩展指引

- 新增用例方法加到对应职责 Mixin，由 `service.py` 的 `DriveService` 组合；共享常量与纯函数放 `library/normalization.py`，不新建平行服务或第二套权限逻辑。
- 所有写操作必须经 `uow_factory` 创建独立工作单元，归属与权限校验留在本层。

## 验证

```bash
cd api
python -m pytest tests/app/application/drive -q
```
