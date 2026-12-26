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
├── i18n/  # 接口文案本地化（语言解析 / 词典 / 消息键）
└── metrics/  # Prometheus 指标定义与观测函数（SSE/运行时/沙箱/LLM/MCP/Agent/自动化）。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `config.py` | 进程级配置定义（含嵌入服务连接/模型默认常量）。 |
| `features.py` | 运行时功能开关，按交互/助理/资料库/权限/国际化分组（含 `I18N_MODE`、`REPLY_LANGUAGE_MODE` / `REPLY_LANGUAGE_GUARD_ENABLED`、`ASK_USER_OPTIONS_ENABLED`、`PERMISSION_ENFORCE_MODE`（缺省 `on`，非法值 fail-closed）、`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY`、`CREDITS_ENABLED` 积分预检与扣减默认开启可显式关闭、`TURN_USAGE_ENABLED` 每轮 token 明细默认开启可显式关闭、`CREDITS_RECHARGE_ENABLED` 默认开启可显式关闭等；资料库与订阅计划默认开启，组织控制台默认关闭） |
| `security.py` | JWT令牌生成/验证 + 密码哈希 + Token黑名单 + 用户身份校验 |
| `system_settings.py` | 系统设置运行时覆盖层(DB > config.yaml > core/config.py) |
| `timeutil.py` | 时间基准工具 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`i18n/`](./i18n/README.md) | 接口文案本地化：请求语言解析、英文源翻译、结构化消息键与词典数据。 |
| [`metrics/`](./metrics/README.md) | Prometheus 指标定义与观测函数（SSE/运行时/沙箱/LLM/MCP/Agent/自动化）。 |

## 依赖与边界

- 被各层引用；不得依赖 `application` / `interfaces` / `infrastructure`，`domain` 仅允许经 `domain.ports` 访问运行期能力端口，避免循环依赖。
- 配置与开关只在此层读取环境变量，业务层通过注入使用。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
