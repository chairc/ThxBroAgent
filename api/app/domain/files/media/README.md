# domain/files/media

媒体协调器：统一处理图片/音视频等媒体产物。

## 目录结构

```text
media/
├── __init__.py  # 包入口
├── image_types.py  # 图片格式判定纯函数(LLM白名单/扩展名守卫)
└── media_coordinator.py  # 7.0巨类拆分(AgentTaskRunner → 协作组件): 媒体协调器。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `image_types.py` | `is_supported_image` / `is_llm_safe_image_mime` 与 `LLM_SAFE_IMAGE_MIME_TYPES`：无 IO 的图片格式判定，供工具结果过滤、附件与 view_image 守卫复用 |
| `media_coordinator.py` | 7.0巨类拆分(AgentTaskRunner → 协作组件): 媒体协调器。 |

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
