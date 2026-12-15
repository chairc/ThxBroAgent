# interfaces/schemas/identity

认证、第三方登录与账号注销请求/响应 Schema。

## 目录结构

```text
identity/
├── __init__.py  # 包入口
├── account_deletion.py  # 账号注销、恢复与管理员待注销列表 Schema
├── assistant_style.py  # 助理风格设置请求/响应Schema
├── auth.py  # 认证请求/响应Schema
└── third_party.py  # 第三方登录/绑定 Schema
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `account_deletion.py` | 注销影响预览、再验证 challenge/受理/恢复/撤销 DTO，以及管理员待注销分页列表 DTO |
| `assistant_style.py` | `AssistantStyleResponse` / `AssistantStyleUpdateRequest`（语气、人设预设、自定义人设文本） |
| `auth.py` | 认证、邮箱注册 challenge、邮箱密码登录与公开注册渠道 DTO |
| `third_party.py` | `LoginMethodsResponse`、授权/回调/绑定列表/解绑 DTO |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/schemas/README.md](../README.md)
