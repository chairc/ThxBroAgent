# domain/projects/repositories

项目仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── project_repository.py  # 项目仓储协议定义
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `project_repository.py` | 项目仓储协议定义 |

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
- 上层包：[domain/projects/README.md](../README.md)

`project_repository.py` get_by_id 默认普通读取，for_update 用于写事务。
