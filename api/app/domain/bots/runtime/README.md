# domain/bots/runtime

Bot 运行注册表（心跳/终态/深度反查/清理）。

## 目录结构

```text
runtime/
├── __init__.py  # 包入口
└── run_registry.py  # Q3 Bot运行注册表 - 委派实例的心跳/终态/深度反查/stale清理
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `run_registry.py` | Q3 Bot运行注册表 - 委派实例的心跳/终态/深度反查/stale清理 |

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
- 上层包：[domain/bots/README.md](../README.md)
