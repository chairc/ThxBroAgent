# domain/bots/models

Bot 注册表与运行时配置模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── bot.py  # Bot 注册表领域模型（U1 只读目录）
└── bot_runtime.py  # Bot 运行时配置契约（U2）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `bot.py` | Bot 注册表领域模型（U1 只读目录） |
| `bot_runtime.py` | Bot 运行时配置契约（U2） |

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
