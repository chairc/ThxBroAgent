# bootstrap

组合根：只做对象构造、依赖装配与进程生命周期编排，不含业务规则。

## 目录结构

```text
bootstrap/
├── __init__.py  # 包入口
├── legacy_model_import.py  # 旧版四档模型配置一次性导入（幂等，升级路径）
├── lifecycle.py  # 进程生命周期编排：启动/关闭钩子的唯一入口。
└── wiring/  # 按业务域拆分的依赖工厂：把基础设施实现装配到应用服务与端口上，单例语义保持不变。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `legacy_model_import.py` | 启动时把 `config.yaml` 四档模型与遗留密钥导入 `llm_models`（表非空即跳过）；阶段二后保留一个版本。 |
| `lifecycle.py` | 进程生命周期编排：启动/关闭钩子的唯一入口。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`wiring/`](./wiring/README.md) | 按业务域拆分的依赖工厂：把基础设施实现装配到应用服务与端口上，单例语义保持不变。 |

## 依赖与边界

- 可依赖全部业务层与基础设施层完成装配；不得包含业务规则。
- 业务代码不得反向 import `bootstrap`（独立脚本启动装配除外）。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
