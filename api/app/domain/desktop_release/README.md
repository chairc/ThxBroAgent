# domain/desktop_release

桌面端发布领域包：发布记录模型与仓储协议。

## 目录结构

```text
desktop_release/
├── __init__.py  # 包入口
├── models/  # 桌面端发布记录领域模型。
└── repositories/  # 桌面端发布记录仓储协议。
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 桌面端发布记录领域模型。 |
| [`repositories/`](./repositories/README.md) | 桌面端发布记录仓储协议。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[domain/README.md](../README.md)
