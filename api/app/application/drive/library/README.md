# drive/library

文件库能力子包：权限辅助、节点、内容、共享、配额与归一化

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
access.py
content.py
entries.py
normalization.py
quota.py
sharing.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `access.py` | `DriveAccessMixin` | 节点加载、有效权限解析、父目录/所有者校验、配额校验与快照辅助 |
| `entries.py` | `DriveEntriesMixin` | 节点列表/检索/上传/新建/重命名移动/删除/收藏 |
| `content.py` | `DriveContentMixin` | 文本正文读写、附件快照、下载与直链 |
| `sharing.py` | `DriveSharingMixin` | Agent 写授权、站内共享、外链与公开下载限流 |
| `quota.py` | `DriveQuotaMixin` | 云空间用量与配额管理 |
| `normalization.py` | `normalize_entry_name` / `resolve_content_kind` / `normalize_utc` | 名称校验、正文类型判断与乐观锁时间归一（经 `drive/service.py` 再导出） |

## 依赖

- 跨业务域：`errors`、`core.i18n`
- 领域层：`domain/drive`、`domain/ports/storage/uow.py`
- 基础设施：无（经 UoW 端口）
- 核心配置：无

## 使用方

`app/application/drive/service.py`（`DriveService` 组合本子包 Mixin）

## 扩展指引

- 新增用例方法加到对应职责 Mixin 并在 `drive/service.py` 组合；共享常量与纯函数只放 `normalization.py`，不跨子包直接 import 私有实现。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
