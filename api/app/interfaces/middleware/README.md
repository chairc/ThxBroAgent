# interfaces/middleware

全局中间件：JWT 认证与账户状态/认证版本校验。

## 目录结构

```text
middleware/
├── __init__.py  # 包入口
└── auth.py  # 全局认证中间件 - 强制所有业务接口携带JWT令牌
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `auth.py` | 全局认证中间件 - 强制所有业务接口携带JWT令牌；校验账户启用状态与 `auth_version`，注销冻结后旧令牌立即失效；令牌黑名单查询在 Redis 未初始化或运行期断连时 fail-open（告警一次），避免缓存故障放大为全站 401/500；把已加载的领域用户写入 `request.state.user`，供 `get_current_user` 与 RBAC 复用，单请求只查一次库 |

## 依赖与边界

- 只做认证、请求上下文等横切关注点；不写业务规则。
- 白名单路径必须显式声明并覆盖测试，避免误放行受保护接口。
- 401 文案以英文为源，经 `app/core/i18n` 按请求语言渲染；关闭态恒为 legacy 中文。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[interfaces/README.md](../README.md)
