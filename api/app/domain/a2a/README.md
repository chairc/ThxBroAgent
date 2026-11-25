# domain/a2a

A2A 入站领域包：入站请求模型与仓储协议。

## 目录结构

```text
a2a/
├── __init__.py  # 包入口
├── models/  # A2A 入站请求领域模型。
└── repositories/  # A2A 入站与服务配置仓储端口。
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | A2A 入站请求领域模型。 |
| [`repositories/`](./repositories/README.md) | A2A 入站与服务配置仓储端口。 |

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
