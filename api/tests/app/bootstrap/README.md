# bootstrap 测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_deployment_models.py` | 部署相关配置模型与默认值/校验 |
| `test_agent_wiring_degraded.py` | 无官方模型时的 AgentService 降级装配、搜索栈回落与官方模型就绪后的单例重建判定 |
| `test_runtime_config_sources.py` | 运行期配置来源读取（config.yaml 配置段、环境变量覆盖、experiments.yaml 探测与缺失降级） |
| `test_lifecycle_lifespan.py` | 应用生命周期：完整启动/关闭顺序、启动步骤失败降级不阻断、迁移开关与日志重配、关闭失败/Agent 超时后继续释放、重复启停安全 |

## 验证

```bash
cd api
python -m pytest tests/app/bootstrap -q
```
