# domain/sessions/lifecycle

取消协调与会话生命周期守卫。

## 目录结构

```text
lifecycle/
├── __init__.py  # 包入口
├── cancellation_coordinator.py  # 7.0巨类拆分(AgentTaskRunner → 协作组件): 取消协调器。
└── session_lifecycle_guard.py  # 7.0巨类拆分收官组件: 会话生命周期守卫。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `cancellation_coordinator.py` | 7.0巨类拆分(AgentTaskRunner → 协作组件): 取消协调器。 |
| `session_lifecycle_guard.py` | 7.0巨类拆分收官组件: 会话生命周期守卫。启动心跳文案按会话工作语言渲染（`status_text("prepare_env")`），降级总结按会话历史用户消息语言输出中英；开关关闭时保持中文原文。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。
- 终局记忆提取经 `app.domain.ports.runtime.providers.get_memory_extractor` 调用，组合根未注册时跳过。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/sessions/README.md](../README.md)
