# domain/agents/runtime

任务运行时、沙箱引导、执行环境与进展监督。

## 目录结构

```text
runtime/
├── __init__.py  # 包入口
├── agent_task_runner.py  # Agent 任务运行时门面（构造依赖/Flow 创建/事件转发与协调组件访问）。
├── agent_task_runner_lifecycle.py  # 任务执行生命周期 Mixin（invoke 包装、事件泵、异常映射、资源清理与后台回写）。
├── execution_env.py  # 执行环境路由器(E2统一工具协议收口, AF轮)
├── sandbox_bootstrap.py  # 7.0巨类拆分收官组件: 运行时引导器。
└── watchdog_service.py  # Q1进展监督器(Watchdog): 独立于执行循环的过程监督(对齐Super-Agent Watchdog设计)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `agent_task_runner.py` | Agent 任务运行时门面；按 `turn_model_meta` 给助手消息打模型标识(`model_id/model_name/model_scope`)，并在本轮模型无视觉能力且消息含图片时下发 46004 降级提示。 |
| `agent_task_runner_lifecycle.py` | 任务执行生命周期 Mixin：`invoke` usage 作用域与累加器刷盘、`_invoke_inner` 事件泵/取消/异常收口、技能使用落库、资源销毁与清理委托。 |
| `execution_env.py` | 执行环境路由器(E2统一工具协议收口, AF轮)；`build_env_hint_blocks(snapshot, language)` 的 `[执行面更新]` 块与交付规则按工作语言渲染（标记保持原样） |
| `sandbox_bootstrap.py` | 7.0巨类拆分收官组件: 运行时引导器。 |
| `watchdog_service.py` | Q1进展监督器(Watchdog): 独立于执行循环的过程监督(对齐Super-Agent Watchdog设计)；`assess(language=...)`、`build_correction_hint(..., language)` 与 `build_user_notice(..., language)` 按工作语言渲染语义评估提示、规则原因与用户说明 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/agents/README.md](../README.md)

`agent_task_runner.py` 向用量审计返回已转为错误事件的异常类型，保持等待与取消语义。
