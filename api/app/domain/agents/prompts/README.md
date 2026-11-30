# 提示词包（`app/domain/agents/prompts`）

Agent 各阶段提示词的集中存放位置，位于 `api/app/domain/agents/` 下。由 `orchestration` 与 `runtime` 的 Agent/Flow 读取，不反向依赖 `application` / `interfaces` / `infrastructure`。

## 目录结构

```
prompts/
├── zh/                # 中文提示词包（母版）
│   ├── __init__.py
│   ├── system.py      # 系统提示词核心（身份、环境、通用约束）
│   ├── planner.py     # 规划阶段提示词
│   └── react.py       # 执行阶段提示词
├── en/                # 英文提示词包（按中文母版逐段改写）
├── fragments/         # 公共提示词片段（按类别拆分，_ZH/_EN 成对）
│   ├── __init__.py    # 统一再导出全部片段
│   ├── attachments.py # 附件处理：扩展名映射、图片决策树、并行去重、技能优先级
│   ├── delivery.py    # 交付：自检清单、格式/工艺规范、未收口项、验收标准、期望对齐
│   ├── execution.py   # 执行：持久化、部分完成、异步决策、预算、工具选择、步骤措辞
│   ├── data_tools.py  # 数据与工具：中文字体、数据完整性、截断、压缩恢复、失败升级
│   ├── skills.py      # 技能：匹配评估、优先级、技能沉淀提取
│   ├── watchdog.py    # 看门狗：评估、纠偏、重规划
│   └── automation.py  # 自动化：Webhook 语义过滤、例行流程提取
└── registry/          # 提示词包登记处
    ├── packs.py       # PromptPack、PROMPT_PACKS、get_prompt_pack
    ├── manifest.py    # 中文源哈希锁：检测中文改动、刷新同步基线
    └── prompt_manifest.json # 中文源哈希基线（由 manifest --sync 生成）
```

## 模块职责

| 模块 | 职责 |
| --- | --- |
| `zh/system.py` | 系统提示词主体（中文母版），引用 `fragments` 中的交付、附件等片段 |
| `zh/planner.py` | 规划阶段提示词（中文母版），引用附件、工具选择、执行策略类片段 |
| `zh/react.py` | 执行阶段提示词（中文母版），引用执行、数据、工具类片段 |
| `en/*.py` | 英文提示词包，与中文母版结构、占位符一一对应；仅保留运行时契约字面量（`[系统提示]`、`[执行面更新]`、判据前缀） |
| `fragments/__init__.py` | 片段统一出口，外部只依赖该路径 |
| `fragments/*.py` | 各领域片段常量，按上表分类存放 |
| `registry/packs.py` | 按工作语言登记提示词包；中文提问用中文包，其余语言用英文包；`localize_assistive_prompt()` 为记忆/例程/技能蒸馏补语言块 |
| `registry/manifest.py` | 中文源哈希基线，用于强制中英同步 |

## 引用约定

- 片段统一从包入口导入，避免调用方绑定具体子模块：

```python
from app.domain.agents.prompts.fragments import (
    DELIVERY_SELF_CHECK_ZH,
    TOOL_SELECTION_GUIDE_ZH,
)
```

- 提示词模块之间不得互相导入片段以外的内容，禁止在 `fragments/` 中反向导入 `zh/system.py` / `zh/planner.py` / `zh/react.py`。
- 分类判定、检索重排、话题切换、例程渲染等**内部判定提示词**随所属模块维护（本地 `_ZH`/`_EN` 常量），按输入语言选择，不进入本包。
- `fragments` 内的片段必须是无状态字符串，不包含 `.format` 占位符（避免与各 prompt 自身占位符冲突）。

## 新增与修改规范

1. 先判断归属类别，放入对应子模块；无法归类时再考虑新增子模块。
2. 新增片段必须同时提供 `_ZH` 与 `_EN` 版本（数量保持一致），并在 `fragments/__init__.py` 中导出。
3. 片段内容只描述"数据型规则"（扩展名映射、清单条目等）；"行为型约束"应留在各 prompt 中强化。
4. 修改片段文案后，同步检查 `zh/system.py` / `zh/planner.py` / `zh/react.py` 的引用与相关提示词测试。
5. 不在 `prompts/` 下新增平行片段文件；确需调整结构时按 `.specs/` 规格流程执行。

## 中英双语与同步门禁

- **中文是唯一母版**：`zh/system.py` / `zh/planner.py` / `zh/react.py` 与全部 `_ZH` 片段为源文本，英文包按中文逐段改写，不增删规则。
- 改中文必须同提交改英文；中文改动后 `tests/app/domain/test_prompt_packs.py::test_manifest_is_in_sync` 会失败，提示先同步英文再刷新基线：

```bash
cd api
python -m app.domain.agents.prompts.registry.manifest --sync
```

- 提示词包选择：工作语言为 `zh` 用中文包，其余语言（含未判定）用英文包；语言块另行注入。

## 验证

```bash
cd api
uv run python -m pytest -q

# 导入冒烟
uv run python - <<'PY'
from app.domain.agents.prompts.zh import system, planner, react
from app.domain.agents.prompts import fragments

print("prompts import ok", len([n for n in dir(fragments) if n.isupper()]))
PY
```
