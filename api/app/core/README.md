# core

进程级配置、安全、功能开关、系统设置覆盖、时间基准与指标定义。

## 目录结构

```text
core/
├── __init__.py  # 包入口
├── config.py  # 进程级配置定义。
├── features.py  # 运行时功能开关
├── security.py  # JWT令牌生成/验证 + 密码哈希 + Token黑名单 + 用户身份校验
├── system_settings.py  # 系统设置运行时覆盖层(DB > config.yaml > core/config.py)
├── timeutil.py  # 时间基准工具
└── metrics/  # Prometheus 指标定义与观测函数（SSE/运行时/沙箱/LLM/MCP/Agent/自动化）。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `config.py` | 进程级配置定义。 |
| `features.py` | 运行时功能开关 |
| `security.py` | JWT令牌生成/验证 + 密码哈希 + Token黑名单 + 用户身份校验 |
| `system_settings.py` | 系统设置运行时覆盖层(DB > config.yaml > core/config.py) |
| `timeutil.py` | 时间基准工具 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`metrics/`](./metrics/README.md) | Prometheus 指标定义与观测函数（SSE/运行时/沙箱/LLM/MCP/Agent/自动化）。 |

## 依赖与边界

- 被各层引用；不得依赖 `application` / `interfaces` / `infrastructure`，避免循环依赖。
- 配置与开关只在此层读取环境变量，业务层通过注入使用。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
