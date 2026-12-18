# domain/desktop_release/repositories

桌面端发布记录仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── desktop_release_repository.py  # 桌面端发布记录仓储协议(AV轮版本管理)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `desktop_release_repository.py` | 桌面端发布记录仓储协议(AV轮版本管理)；`list_all` 支持 `offset` 分页，`count_all` 提供全量计数 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/desktop_release/README.md](../README.md)
