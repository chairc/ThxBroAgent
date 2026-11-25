# domain/bots/compat

legacy A2A → Bot 投影规则（纯函数）。

## 目录结构

```text
compat/
├── __init__.py  # 包入口
└── legacy_mapping.py  # legacy A2A -> Bot 投影规则（纯函数）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `legacy_mapping.py` | legacy A2A -> Bot 投影规则（纯函数） |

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
