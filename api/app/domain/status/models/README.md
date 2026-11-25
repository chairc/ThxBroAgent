# domain/status/models

健康状态模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── health_status.py  # 健康状态模型。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `health_status.py` | 健康状态模型。 |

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
- 上层包：[domain/status/README.md](../README.md)
