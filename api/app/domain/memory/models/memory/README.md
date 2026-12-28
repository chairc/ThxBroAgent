# 记忆模型包（`app/domain/memory/models/memory`）

工业级记忆模型的实现位置：`Memory` 仍是一个 Pydantic 模型，字段集中声明，方法按职责拆入纯方法 mixin。原单文件 `memory.py` 的导入路径保持不变。

## 目录结构

```
memory/
├── __init__.py            # 统一再导出原模块全部顶层名称
├── core.py                # CompressionLevel / KeyFact / MemoryMetrics / 阈值常量 / 共享 logger
├── model.py               # Memory 字段声明 + mixin 组合
├── messages.py            # 消息增删查、脏标记、回滚、压缩判据
├── pressure.py            # token 上限检查与压缩压力预测
├── content.py             # 多模态内容文本提取与数据解包
├── truncation.py          # 工具结果统一/动态截断、图片剥离
├── browser_truncation.py  # 浏览器视图/交互元素截断与内容驱逐
├── compression.py         # 工具内容压缩、连续消息合并、compact/emergency/auto
├── summary.py             # 摘要构建、关键事实提取与注入、任务上下文重置
└── sanitize.py            # tool_calls 与 tool 结果配对修复
```

## 模块职责

| 模块 | 主要方法 |
| --- | --- |
| `core.py` | `CompressionLevel`、`KeyFact`、`MemoryMetrics`、由 `MemoryConfig` 派生的阈值常量 |
| `model.py` | `Memory` 字段（`messages` / `key_facts` / `session_summary` / `task_state` / `metrics` / `_dirty`）与 mixin 组合 |
| `messages.py` | `dirty`、`mark_clean`、`add_message(s)`、`get_messages`、`roll_back`、`should_compress`、`is_context_overflow` |
| `pressure.py` | `check_token_limit`、`predict_token_pressure` |
| `content.py` | `_extract_text_from_content`、`_unpack_content_data` |
| `truncation.py` | `truncate_tool_result`、`truncate_tool_result_dynamic`、`_get_standard_max_len`、`_truncate_content_internal`、`strip_image_data` |
| `browser_truncation.py` | `_truncate_browser_view_result`、`_truncate_interactive_elements`、`_truncate_field_to_fit`、`evict_image_data`、`evict_browser_view_content` |
| `compression.py` | `compact`、`emergency_compact`、`auto_compact`、`_compress_tool_content`（类型分发，browser/shell/file 压缩由 `_compress_browser_view_content`/`_compress_shell_content`/`_compress_file_content` 承载）、`_merge_consecutive_tool_messages` |
| `summary.py` | `extract_key_facts`（按角色拆分的提取辅助 `_collect_user_key_facts` / `_collect_tool_key_facts` / `_collect_assistant_key_facts`）、`get_key_facts_text`、`get_summary_for_injection`、`reset_task_context` |
| `sanitize.py` | `sanitize_tool_message_pairing`、`_should_preserve_reasoning` |

## 组合关系

```text
Memory
├── MemoryMessageMixin        messages.py
├── MemoryPressureMixin       pressure.py
├── MemoryContentMixin        content.py
├── MemoryTruncationMixin     truncation.py   → content / browser_truncation
├── MemoryBrowserTruncationMixin  browser_truncation.py
├── MemoryCompressionMixin    compression.py  → content
├── MemorySummaryMixin        summary.py
├── MemorySanitizeMixin       sanitize.py
└── BaseModel
```

依赖方向为 `model → mixins → core`，截断与压缩仅在需要时单向依赖内容解析，禁止出现反向或环形依赖。

## 使用方式

统一从包入口导入，外部调用方无需感知子模块：

```python
from app.domain.memory.models.memory import (
    Memory,
    CompressionLevel,
    _HIGH_PRESSURE_TRUNCATE_MAX,
    _COMPRESSION_STRATEGY,
    _BROWSER_VIEW_TOOLS,
)
```

## 新增与修改规范

1. 字段只能加在 `model.py` 的 `Memory` 类体内；mixin 不写类级注解、不继承 `BaseModel`，避免被 Pydantic 识别为字段。
2. 新方法按职责放入对应 mixin；阈值一律来自 `MemoryConfig`，通过 `core.py` 的常量引用，禁止在方法内硬编码。
3. mixin 间调用静态方法时，使用所属 mixin 类名（如 `MemoryTruncationMixin._get_standard_max_len(...)`），不要引用 `Memory`，否则会产生循环导入。
4. 日志统一使用 `core.logger`，保持 logger 名称与拆分前一致。
5. 需要对外暴露的新名称，在 `__init__.py` 中同步再导出。
6. 不改压缩策略、阈值语义与关键事实规则；确需调整时按 `.specs/` 规格流程执行。

## 验证

```bash
cd api
uv run python -m pytest -q

# 模型与静态方法冒烟
uv run python - <<'PY'
from app.domain.memory.models.memory import Memory

memory = Memory()
memory.add_message({"role": "user", "content": "hi"})
assert memory.dirty and not memory.empty
Memory._get_standard_max_len("read_file")
Memory.truncate_tool_result('{"content": "x"}', "read_file")
print("memory import ok")
PY
```
