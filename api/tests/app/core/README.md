# core 测试

进程配置、i18n 目录、OIDC/OSS 配置与权限执行模式测试。

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_i18n_catalog.py` | 接口文案字典结构与占位符一致性 |
| `test_i18n_locale.py` | 语言解析与 locale 归一化 |
| `test_oidc_settings.py` | OIDC 配置校验与生产校验 |
| `test_oss_settings.py` | 对象存储配置与端点校验 |
| `test_permission_enforce_mode.py` | `PERMISSION_ENFORCE_MODE` 默认 on / 非法值 fail-closed |

## 验证

```bash
cd api
python -m pytest tests/app/core -q
```
