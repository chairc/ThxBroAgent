# bootstrap 测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_deployment_models.py` | 部署相关配置模型与默认值/校验 |
| `test_runtime_config_sources.py` | 运行期配置来源读取（config.yaml 配置段、环境变量覆盖、experiments.yaml 探测与缺失降级） |

## 验证

```bash
cd api
python -m pytest tests/app/bootstrap -q
```
