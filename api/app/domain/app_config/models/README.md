# domain/app_config/models

应用运行时配置领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── app_config.py  # 运行时配置领域模型，含登录与默认关闭的注册策略。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `app_config.py` | 运行时配置领域模型，含登录开关、默认关闭的注册渠道及第三方联系方式策略。 |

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
- 上层包：[domain/app_config/README.md](../README.md)
