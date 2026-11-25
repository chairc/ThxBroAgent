# infrastructure/persistence/desktop_release/models

桌面端发布记录 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── desktop_release.py  # 桌面端发布记录表ORM模型(AV轮版本管理)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `desktop_release.py` | 桌面端发布记录表ORM模型(AV轮版本管理) |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/desktop_release/README.md](../README.md)
