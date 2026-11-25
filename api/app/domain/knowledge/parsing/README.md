# domain/knowledge/parsing

二进制文档文本抽取与分块。

## 目录结构

```text
parsing/
├── __init__.py  # 包入口
├── binary_extractors.py  # 知识库二进制文档文本抽取器(Word/Excel/PPT/PDF)
└── chunker.py  # 知识文档分块器: 段落优先 + 尺寸滑窗 + 重叠
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `binary_extractors.py` | 知识库二进制文档文本抽取器(Word/Excel/PPT/PDF) |
| `chunker.py` | 知识文档分块器: 段落优先 + 尺寸滑窗 + 重叠 |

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
- 上层包：[domain/knowledge/README.md](../README.md)
