# domain/bots/repositories

Bot 注册表仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── bot_repository.py  # Bot 注册表仓库协议（U1 只读目录 + legacy 回填；U2 会话绑定）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `bot_repository.py` | Bot 注册表仓库协议（U1 只读目录 + legacy 回填；U2 会话绑定） |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/bots/README.md](../README.md)
