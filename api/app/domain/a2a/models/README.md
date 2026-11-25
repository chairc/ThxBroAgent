# domain/a2a/models

A2A 入站请求领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── a2a_inbound.py  # A2A 入站领域模型（U5）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a_inbound.py` | A2A 入站领域模型（U5） |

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
- 上层包：[domain/a2a/README.md](../README.md)
