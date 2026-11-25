# 媒体能力端口（`app/domain/ports/media`）

领域层所需的媒体处理能力契约，实现由基础设施层提供并由组合根注入。

## 目录结构

```
media/
└── image_compressor.py  # IImageCompressor
```

## 模块职责

| 模块 | 契约 | 消费方 |
| --- | --- | --- |
| `image_compressor.py` | `IImageCompressor` | `domain/agents/tools/file.py`（`view_image`）、`domain/files/delivery/delivery_coordinator.py` |

## 约束

- 端口只定义契约，禁止 IO、读配置、创建客户端或依赖 `infrastructure`。
- 图片格式判定属于纯函数，位于 `domain/files/media/image_types.py`，不进端口。
