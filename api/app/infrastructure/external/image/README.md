# infrastructure/external/image

图片附件压缩。

## 目录结构

```text
image/
├── __init__.py  # 包入口
└── image_compressor.py  # 用户图片附件压缩器(多模态直发LLM前置处理)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `image_compressor.py` | 图片压缩实现：`compress_image_to_data_url`、`ImageCompressorAdapter`（实现 `domain/ports/media/image_compressor.IImageCompressor`）；图片格式判定函数从 `domain/files/media/image_types.py` 再导出以保持调用兼容 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
