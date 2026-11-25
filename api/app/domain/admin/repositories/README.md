# domain/admin/repositories

管理端权限与系统设置仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── permission_repository.py  # 权限与授权仓储端口。
└── system_setting_repository.py  # 系统设置仓储协议
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `permission_repository.py` | 权限与授权仓储端口。 |
| `system_setting_repository.py` | 系统设置仓储协议 |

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
- 上层包：[domain/admin/README.md](../README.md)
