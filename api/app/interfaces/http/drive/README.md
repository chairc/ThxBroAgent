# interfaces/http/drive

文件库 HTTP 路由。

## 目录结构

```text
drive/
├── __init__.py
└── drive_routes.py  # /api/drive 路由与开关守卫
```

## 模块与入口

| 文件 | 主要函数 | 说明 |
| --- | --- | --- |
| `drive_routes.py` | `require_library_enabled` | `LIBRARY_ENABLED=off` 时全部端点 404 |
| `drive_routes.py` | `list_entries` / `get_entry` / `create_folder` | 文件库列表、详情与新建文件夹 |
| `drive_routes.py` | `upload_file` | 上传文件到文件库（multipart） |
| `drive_routes.py` | `create_text_file` / `get_text_content` / `save_text_content` | 新建、读取与保存文本文件 |
| `drive_routes.py` | `create_attachment` | 生成加入对话的文件快照 |
| `drive_routes.py` | `get_download_url` / `download_entry` | 预签名直链与代理下载 |
| `drive_routes.py` | `search_entries` / `set_favorite` | 权限内搜索与收藏 |
| `drive_routes.py` | `grant_agent_write` | 授予 Agent 会话级文件写入权限 |
| `drive_routes.py` | `list_shares` / `add_share` / `remove_share` | 站内共享管理 |
| `drive_routes.py` | `list_share_links` / `create_share_link` / `revoke_share_link` | 外链管理（开关默认关闭） |
| `public_router` | `get_public_meta` / `download_public` | 无需登录的外链元信息与下载（令牌即凭证） |
| `drive_routes.py` | `update_entry` / `delete_entry` / `get_usage` | 重命名/移动、删除与云空间用量 |

## 依赖与边界

- 只做协议转换与参数校验，业务规则在 `application/drive/service.py`。
- 全部端点要求登录；服务层带归属与权限校验。

## 验证

```bash
cd api
python -m pytest tests/app/interfaces/endpoints/test_drive_routes.py -q
```

## 相关

- 上层包：[interfaces/http/README.md](../README.md)
