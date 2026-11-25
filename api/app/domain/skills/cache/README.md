# domain/skills/cache

技能提示词缓存。

## 目录结构

```text
cache/
├── __init__.py  # 包入口
└── prompt_cache.py  # Skills提示词缓存 - 应用启动时预生成技能索引基础提示词，运行时按需追加会话级上下文
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `prompt_cache.py` | Skills提示词缓存 - 应用启动时预生成技能索引基础提示词，运行时按需追加会话级上下文 |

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
- 上层包：[domain/skills/README.md](../README.md)
