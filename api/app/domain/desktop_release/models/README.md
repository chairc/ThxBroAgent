# domain/desktop_release/models

桌面端发布记录领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── desktop_release.py  # 桌面端发布记录领域模型(AV轮版本管理)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `desktop_release.py` | 桌面端发布记录领域模型(AV轮版本管理) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/desktop_release/README.md](../README.md)
