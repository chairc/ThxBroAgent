# app_config 应用层测试

模型目录、模型健康巡检、用量聚合与配置守卫测试。

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_base_url_guard.py` | 模型 Base URL 校验与内网地址保护 |
| `test_model_catalog_service.py` | 模型目录 CRUD、角色派生、默认模型解析与积分倍率校验（0=免费） |
| `test_model_probe.py` | 模型连通性巡检与健康状态回写 |
| `test_model_quota.py` | 模型用量配额与限额判定 |
| `test_model_resolver.py` | 聊天模型解析（个人默认 → 官方默认 / 角色模型） |
| `test_model_usage_aggregate.py` | 用量按模型/用户/日期聚合 |

## 验证

```bash
cd api
python -m pytest tests/app/application/app_config -q
```
