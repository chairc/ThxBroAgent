# domain/sessions/context

阶段状态块、上下文溢出句柄与任务笔记。

## 目录结构

```text
context/
├── __init__.py  # 包入口
├── state_block.py  # U4 阶段切换状态块（纯函数，无 IO）
├── store.py  # 上下文分层句柄登记处(E4 Inline & Spill): 超长工具结果移出窗口后的显式召回入口
└── task_notes.py  # U5 任务工作笔记（复用 sessions.memories JSONB，不建表）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `state_block.py` | U4 阶段切换状态块（纯函数，无 IO） |
| `store.py` | 上下文分层句柄登记处(E4 Inline & Spill): 超长工具结果移出窗口后的显式召回入口 |
| `task_notes.py` | U5 任务工作笔记（复用 sessions.memories JSONB，不建表） |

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
- 上层包：[domain/sessions/README.md](../README.md)
