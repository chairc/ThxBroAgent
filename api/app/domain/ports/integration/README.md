# domain/ports/integration

集成类端口：浏览器、A2A Card 缓存、VNC 状态。

## 目录结构

```text
integration/
├── __init__.py  # 包入口
├── a2a_card_cache.py  # A2A Agent Card 缓存端口（加载/保存/失效 Agent 卡片）。
├── browser.py  # 浏览器自动化端口。
└── vnc_status_tracker.py  # VNC 连接状态跟踪端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a_card_cache.py` | A2A Agent Card 缓存端口（加载/保存/失效 Agent 卡片）。 |
| `browser.py` | 浏览器自动化端口。 |
| `vnc_status_tracker.py` | VNC 连接状态跟踪端口。 |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/external` 或 `infrastructure/storage`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
