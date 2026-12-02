# infrastructure/external/sso/providers

第三方登录固定适配器（GitHub OAuth App、微信开放平台网站应用扫码）。

## 目录结构

```text
providers/
├── __init__.py  # 包入口
├── base.py      # 超时/响应上限/不跟随重定向/错误归一化
├── github.py    # GitHubAuthProvider
├── wechat.py    # WeChatAuthProvider
└── registry.py  # code → 适配器注册表
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `base.py` | `request_json`、`probe_url`，统一外部请求安全约束 |
| `github.py` | GitHub OAuth App 授权码交换与 primary+verified 邮箱读取 |
| `wechat.py` | 微信 `snsapi_login` 扫码登录与 openid/unionid 归一化 |
| `registry.py` | `get_third_party_provider` / `list_supported_codes` |

## 依赖与边界

- 实现 `domain/ports/identity/third_party.py` 的 `ThirdPartyAuthProvider`。
- 端点、scope 与字段映射固化在代码中，后台不可配置任意网络地址；一律不跟随重定向（`probe_url` 仅把 3xx 视为端点可达）。
- 不得 import `application` / `interfaces` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q tests/app/infrastructure/external/sso
```
