# domain/bots/routing

群聊 @ 直呼解析与群任务角色路由。

## 目录结构

```text
routing/
├── __init__.py  # 包入口
├── mention.py  # U4 群聊 @ 直呼解析契约
└── role_router.py  # S3 群任务角色路由: 把子任务按"岗位(role)"分配给同一群体内的远端 Bot。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `mention.py` | U4 群聊 @ 直呼解析契约 |
| `role_router.py` | S3 群任务角色路由: 把子任务按"岗位(role)"分配给同一群体内的远端 Bot。 |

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
