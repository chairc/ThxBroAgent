# user_settings

用户级个性化偏好的读写入口：当前登录用户的 ThxBro 回复语气与人设。

## 目录结构

```text
user_settings/
├── __init__.py  # 包入口
├── assistant_style_routes.py  # 助理风格与人设路由
└── README.md
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `assistant_style_routes.py` | `GET` / `PUT /api/user-settings/assistant-style`：读取与更新回复语气、人设预设与自定义人设文本；未登录 401，非法取值 400 |

## 契约

- 请求体（PUT，字段均可选，缺省字段保持原值）：`{"tone"?, "persona_preset"?, "persona_text"?}`
- 响应体（统一 `{code,msg,data}`）：`{"tone", "persona_preset", "persona_text", "updated_at"}`
- 枚举：`tone` = `default/concise/professional/warm/humorous`；`persona_preset` = `none/general/engineer/teacher/buddy/custom`
- 用户 ID 只取自令牌（`get_current_user_id`），不接受请求体传入，只读写本人设置

## 依赖与边界

- 只做协议转换：参数校验 → `application.identity.preferences.AssistantStyleService` → 统一响应；不写业务规则。
- 不直接访问数据库，数据读写经应用服务与 UoW。

## 验证

```bash
cd api
python -m pytest -q tests/app/interfaces/endpoints/test_assistant_style_routes.py
```

## 相关

- 上层包：[interfaces/http/README.md](../README.md)
- 应用服务：[application/identity/README.md](../../../application/identity/README.md)
