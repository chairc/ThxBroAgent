# interfaces/schemas/app_config

用户端配置 DTO：个人模型与聊天选择器数据结构。

## 目录结构

```text
app_config/
├── __init__.py  # 包入口
└── llm_model.py  # 个人模型/聊天选择器 DTO
```

## 模块与入口

| 文件 | 主要类 | 说明 |
| --- | --- | --- |
| `llm_model.py` | `PersonalLLMModelUpsertRequest` / `PersonalLLMModelItem` / `ChatModelItem` / `ChatModelListResponse` | 个人模型创建更新、列表项与聊天可用模型；响应不含密钥明文。 |

## 依赖与边界

- 只承载 DTO 与领域模型映射；不写业务规则、不访问数据库。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[interfaces/schemas/README.md](../README.md)
