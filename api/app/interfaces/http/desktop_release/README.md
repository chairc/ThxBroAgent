# interfaces/http/desktop_release

桌面端版本查询与发布管理路由。

## 目录结构

```text
desktop_release/
├── __init__.py  # 包入口
└── desktop_release_routes.py  # 桌面端版本管理路由(AV轮): 管理端发布/历史/删除 + 匿名最新版查询
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `desktop_release_routes.py` | 桌面端版本管理路由(AV轮): 管理端发布/历史/删除 + 匿名最新版查询；管理端接口按 `admin.releases.read/write` 判定；历史列表支持可选 `page`/`page_size` 后台分页与响应 `pagination`（不传分页参数保持最近 50 条） |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务或 `bootstrap/wiring` 装配入口注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
