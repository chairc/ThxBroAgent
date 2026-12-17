# SSO / 第三方登录适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_oidc_client.py` | OIDC 发现、令牌交换、用户信息解析与失败路径 |
| `test_third_party_providers.py` | 第三方登录固定适配器（GitHub / 微信）授权与回调处理 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/sso -q
```
