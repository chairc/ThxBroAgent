# domain/files/utils

文件名处理工具（编码/解码/格式化，兼容中文）。

## 目录结构

```text
utils/
├── __init__.py  # 包入口
└── filename_utils.py  # 文件名处理工具 - 统一处理文件名的编码、解码和格式化，支持中文文件名
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `filename_utils.py` | 文件名处理工具 - 统一处理文件名的编码、解码和格式化，支持中文文件名 |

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
- 上层包：[domain/files/README.md](../README.md)
