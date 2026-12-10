# application/identity/preferences

用户个性化偏好的应用用例：ThxBro 回复语气与人设设置。

## 目录结构

```text
preferences/
├── __init__.py  # 包入口
├── service.py  # 助理风格设置读写服务
└── README.md
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `service.py` | `AssistantStyleService.get(user_id)`：读取并按默认值归一化；`AssistantStyleService.update(user_id, payload)`：校验枚举与自定义文本长度后写回 `users.assistant_style`，非 `custom` 预设清空文本 |

## 依赖与边界

- 依赖领域层 `domain/identity/models/assistant_style.py`（归一化与枚举）与 `domain/ports/storage/uow.py`（工作单元）。
- 不直接访问数据库或外部客户端；装配由 `bootstrap/wiring/identity.py` 注入 `uow_factory`。
- 默认值（默认语气 + 无人设）等价于「无风格」，运行期提示词零注入。

## 验证

```bash
cd api
python -m pytest -q tests/app/application/identity/test_assistant_style_service.py
```

## 相关

- 上层包：[application/identity/README.md](../README.md)
- 接口层：[interfaces/http/user_settings/README.md](../../../interfaces/http/user_settings/README.md)
