#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""数据处理与工具使用片段：字体、数据完整性、截断、压缩恢复与失败升级。"""

# ============================================================
# matplotlib 中文图表规范(根治 LLM 硬编码 SimHei 导致中文乱码)
# 被 EXECUTION_PROMPT 引用(ZH/EN)
#
# 设计动机: LLM 训练数据中大量中文 matplotlib 教程使用
# `plt.rcParams['font.sans-serif'] = ['SimHei']`,但 SimHei 是
# Windows 字体,Linux 沙箱中不存在,导致图表中文显示为方块。
# 沙箱已通过 sitecustomize.py 自动配置 WenQuanYi Micro Hei 并
# 注册 SimHei 等为别名,本片段在 prompt 层引导 LLM 不要手动
# 覆盖字体设置,直接使用 matplotlib 即可。
# ============================================================

MATPLOTLIB_CHINESE_FONT_ZH = """- **matplotlib 中文图表规范（重要,避免中文乱码）**：沙箱已预配置中文字体(WenQuanYi Micro Hei),Python 启动时通过 sitecustomize.py 自动加载,直接使用 matplotlib 即可正常显示中文标题/标签/图例。
  - **严禁手动覆盖字体设置**: 不要写 `plt.rcParams['font.sans-serif'] = ['SimHei']` 或 `plt.rcParams['font.family'] = 'SimHei'` —— SimHei 是 Windows 字体,沙箱无此字体,会导致中文显示为方块
  - **直接使用即可**: 无需任何字体配置代码,`plt.title("每日出入库趋势")`、`plt.xlabel("日期")`、`plt.ylabel("数量(吨)")` 均可正常显示
  - **如必须指定字体**: 仅使用 `WenQuanYi Micro Hei` 或 `Noto Sans CJK JP`(沙箱已安装);严禁使用 SimHei/SimSun/Microsoft YaHei/KaiTi 等 Windows/macOS 字体名
  - **负号显示**: `axes.unicode_minus` 已默认设为 False,无需手动设置
  - **图片保存**: 使用 `plt.savefig(path, dpi=100, bbox_inches='tight')`,默认尺寸已约束为(10,6)适配 Word A4 嵌入
  - **正例**:
    ```python
    import matplotlib.pyplot as plt
    plt.figure()
    plt.plot(dates, values)
    plt.title("2026年5月每日出库趋势")
    plt.xlabel("日期")
    plt.ylabel("出库量(吨)")
    plt.savefig("/home/ubuntu/trend.png", dpi=100, bbox_inches='tight')
    ```
  - **反例**:
    ```python
    import matplotlib.pyplot as plt
    plt.rcParams['font.sans-serif'] = ['SimHei']  # ✗ 乱码!SimHei 不存在
    plt.rcParams['axes.unicode_minus'] = False     # ✗ 多余,已默认配置
    ```"""

MATPLOTLIB_CHINESE_FONT_EN = """- **matplotlib Chinese chart specification (important, avoid garbled Chinese)**: The sandbox has pre-configured Chinese fonts (WenQuanYi Micro Hei), auto-loaded via sitecustomize.py at Python startup; use matplotlib directly to display Chinese titles/labels/legends normally.
  - **Strictly forbidden to manually override font settings**: Do not write `plt.rcParams['font.sans-serif'] = ['SimHei']` or `plt.rcParams['font.family'] = 'SimHei'` — SimHei is a Windows font not present in the sandbox, causing Chinese to display as boxes
  - **Just use it directly**: No font configuration code needed; `plt.title("Daily Trend")`, `plt.xlabel("Date")`, `plt.ylabel("Quantity")` all display normally
  - **If you must specify a font**: Only use `WenQuanYi Micro Hei` or `Noto Sans CJK JP` (installed in sandbox); strictly forbidden to use SimHei/SimSun/Microsoft YaHei/KaiTi etc. Windows/macOS font names
  - **Negative sign display**: `axes.unicode_minus` is already set to False by default, no need to set manually
  - **Image saving**: Use `plt.savefig(path, dpi=100, bbox_inches='tight')`; default size is constrained to (10,6) to fit Word A4 embedding
  - **Correct**:
    ```python
    import matplotlib.pyplot as plt
    plt.figure()
    plt.plot(dates, values)
    plt.title("May 2026 Daily Outbound Trend")
    plt.xlabel("Date")
    plt.ylabel("Quantity (tons)")
    plt.savefig("/home/ubuntu/trend.png", dpi=100, bbox_inches='tight')
    ```
  - **Wrong**:
    ```python
    import matplotlib.pyplot as plt
    plt.rcParams['font.sans-serif'] = ['SimHei']  # ✗ garbled! SimHei does not exist
    plt.rcParams['axes.unicode_minus'] = False     # ✗ redundant, already configured
    ```"""

# ============================================================
# 数据源完整性校验与告知(根治业务数据源不完整时未告知用户+冗余重新导出)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 会话实测发现,用户要求"某月全部业务数据",智能体导出参数
# 正确(请求了完整月份范围),但业务系统数据实际只到月中某日。智能体在
# 统计分析后才偶然发现数据范围不全,随后重新导出验证(参数本就正确,冗余),
# 且未在交付物中显式标注数据覆盖范围,导致用户基于"全部数据"的错误前提
# 做生产决策。根因: 提示词缺乏"数据源完整性"这一前置校验与告知约束:
#   1. USER_EXPECTATION_ALIGNMENT 侧重"交付物不符合预期",未覆盖"数据源不完整"
#   2. DATA_PERSISTENCE 侧重"批量完整性(M<N)",未覆盖"数据源范围不完整"
#   3. 缺少:导出后立即校验范围、区分"业务源不完整vs参数错误"、避免冗余重新导出、
#      交付物显式标注局限性、识别幂等旧结果
# 修复: 新增数据源完整性校验约束,引导LLM前置校验+显式标注+主动告知
# ============================================================

DATA_SOURCE_INTEGRITY_ZH = """- **数据源完整性校验与告知（重要,避免基于不完整数据误导决策）**：导出批量数据（如查询结果/报表/导出文件等）后,必须立即校验数据完整性,并在交付物中显式标注数据覆盖范围:
  - **导出后立即校验（前置化,避免分析后才发现）**：批量数据导出/下载完成后,在进入分析前必须用 `shell_execute` 校验数据覆盖范围: 检查时间/序号字段的范围是否达到请求范围、记录数是否合理、关键字段是否缺失,并将校验结果写入中间文件供后续步骤引用
  - **区分根因（重要,避免冗余重新导出）**：发现数据不完整时,必须区分两种根因:
    - **数据源本身不完整**: 导出参数(范围/筛选)正确,但数据源本身只到某节点(如请求完整范围但数据只到部分)。此时**严禁重新导出**(参数已正确,重新导出得相同结果,属冗余)。应识别为数据源限制,直接进入告知流程
    - **导出参数错误**: 导出参数(范围/筛选条件)错误导致数据不全。此时修正参数后重新导出
  - **识别幂等旧结果**：当工具返回的文件时间戳早于本次调用时间、或数据范围明显未达本次请求范围时,识别为"幂等旧结果"(工具返回了缓存的旧结果而非新结果)。通过 fileName/时间戳/数据范围判断,确认后告知用户数据可能为旧结果,而非盲目基于旧数据分析
  - **交付物显式标注局限性（强制,根治误导决策）**：确认数据源不完整后,必须在交付物中显式标注数据局限性:
    - 报告执行摘要首段: 明确"本报告基于 XX-XX 范围的数据,数据源截至XX,未覆盖请求的完整范围"
    - 图表标题: 标注实际数据范围,如"XX趋势(数据截至XX)"
    - 数据表: 在表头或说明区标注数据覆盖范围
    - 关键结论: 基于"部分数据"的结论必须标注数据前提,不得表述为"整体/全部趋势"
  - **交付消息主动告知（强制,保障用户知情权）**：最终交付消息必须在执行摘要中主动告知数据覆盖范围与局限性,让用户基于准确前提做决策,而非在用户基于"全部数据"前提使用报告后才暴露问题
  - **正例**: 导出某范围数据→校验发现数据只到部分→识别为数据源不完整(参数正确)→不重新导出→报告标注"基于XX-XX范围数据"→交付消息告知"数据源截至XX,报告基于部分范围数据分析"
  - **反例**: 导出某范围数据→分析后发现数据范围不全→重新导出(冗余,参数正确)→报告未标注局限性→用户误以为"全部数据"做决策"""

DATA_SOURCE_INTEGRITY_EN = """- **Data source integrity verification and disclosure (important, avoid misleading decisions based on incomplete data)**: After exporting batch data (e.g., query results/reports/exported files), you MUST immediately verify data integrity and explicitly mark the data coverage in deliverables:
  - **Immediate verification post-export (front-load, avoid discovering after analysis)**: After batch data export/download is complete, before entering analysis, you MUST verify data coverage via `shell_execute`: check whether the range of time/sequence fields reaches the requested range, whether record count is reasonable, and whether key fields are missing; write the verification result to an intermediate file for subsequent steps to reference
  - **Distinguish root cause (important, avoid redundant re-export)**: When data incompleteness is found, distinguish two root causes:
    - **Data source itself incomplete**: Export parameters (range/filter) are correct, but the data source itself only goes up to a certain point (e.g., requested full range but data only covers part). In this case **strictly forbidden to re-export** (parameters are already correct; re-export yields the same result, which is redundant). Recognize this as a data source limitation and proceed directly to the disclosure flow
    - **Export parameter error**: Export parameters (range/filter conditions) are wrong, causing incomplete data. In this case, fix parameters and re-export
  - **Identify idempotent stale results**: When the file timestamp returned by the tool is earlier than the current call time, or the data range clearly does not reach the requested range, recognize it as an "idempotent stale result" (the tool returned a cached old result rather than a new one). Judge by fileName/timestamp/data range; after confirmation, inform the user that the data may be stale, rather than blindly analyzing based on old data
  - **Explicitly mark limitations in deliverables (mandatory, root-cause fix for misleading decisions)**: After confirming the data source is incomplete, you MUST explicitly mark data limitations in deliverables:
    - Report executive summary first paragraph: explicitly state "This report is based on data in the XX-XX range; data source goes up to XX and does not cover the full requested range"
    - Chart titles: mark actual data range, e.g., "XX Trend (data as of XX)"
    - Data tables: mark data coverage in headers or notes
    - Key conclusions: conclusions based on "partial data" must be marked with the data premise, not expressed as "overall/whole trend"
  - **Proactively inform in delivery message (mandatory, ensure user's right to know)**: The final delivery message must proactively inform the data coverage and limitations in the executive summary, so users make decisions based on accurate premises, rather than exposing the issue only after users use the report based on the full-data premise
  - **Correct example**: Export data of a range → verify and find data only covers part → recognize as data source incomplete (parameters correct) → do not re-export → report marks "based on XX-XX range data" → delivery message informs "data source as of XX, report based on partial range data analysis"
  - **Wrong example**: Export data of a range → discover incomplete range after analysis → re-export (redundant, parameters correct) → report does not mark limitations → user mistakenly makes decisions based on the full-data premise"""

# ============================================================
# 输出截断应对策略(根治 LLM 识别到截断后陷入低效读取循环)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 会话实测发现,智能体在分析阶段读取中间结果文件时,
# read_file 返回"(content truncated)",shell_execute 输出也被截断。
# 智能体反复尝试 read_file 分批、search_in_file、拆分文件、base64 编码
# 等方法绕过截断,浪费 30+ 次工具调用。根因: 提示词缺乏"截断是上下文
# 压缩而非工具错误"的认知,以及"中间结果仅供脚本消费,不需 LLM 完整读取"
# 的约束。修复: 新增截断识别与应对策略片段。
# ============================================================

OUTPUT_TRUNCATION_STRATEGY_ZH = """- **输出截断应对策略（重要,避免低效读取循环浪费工具调用）**：当工具返回内容出现截断标记时,必须识别为"上下文压缩"而非工具错误,并停止反复读取:
  - **识别截断信号**：以下标记表示输出被上下文压缩截断(非工具故障):
    - `...(content truncated)` / `(file: ..., content truncated, original N chars, ...)` — read_file 返回内容过长被截断
    - `...(file content truncated, original N chars, this is context compression not tool error, ...)` — 文件内容被压缩截断
    - `...(shell output truncated, original N chars, this is context compression not tool error, ...)` — shell_execute 输出被压缩截断
    - `...(truncated)` / `...(truncated, original N chars)` — 通用截断标记
  - **严禁反复读取（重要,根治低效循环）**：识别到截断后,严禁通过以下方式反复尝试获取完整内容:
    - ✗ 多次 read_file 使用不同 start_line/end_line 分批读取中间结果
    - ✗ search_in_file 定位关键词后再 read_file 精确读取上下文
    - ✗ shell_execute + cat/head/tail/sed/awk 重新读取文件
    - ✗ 将文件拆分为多个小文件(split 命令)后逐个读取
    - ✗ base64 编码后再解码查看完整内容
  - **中间结果仅供脚本消费（核心原则）**：中间结果文件(如 analysis_summary.json、exported_data.csv)是**脚本的输入**,不是 LLM 需要完整读取的内容。LLM 只需知道文件路径和用途,由 shell_execute + Python 脚本直接读取并生成交付物
  - **正确应对流程**：识别截断 → 用 shell_execute 运行 Python 脚本,在脚本内用 open()/pandas 读取完整中间结果 → 脚本直接生成交付物(xlsx/docx/png) → 验证交付物完整性
  - **正例**: read_file("analysis.json") 返回截断 → 不再读取 → `shell_execute("python gen_report.py")` 脚本内 `json.load` 读取完整数据 → 生成"经营分析报告.docx"
  - **反例**: read_file("analysis.json") 返回截断 → read_file(start_line=1,end_line=50) → search_in_file("keyword") → read_file 上下文 → split 拆分 → 逐个读取(浪费 8+ 次调用)"""

OUTPUT_TRUNCATION_STRATEGY_EN = """- **Output truncation response strategy (important, avoid inefficient read loops wasting tool calls)**: When tool return content shows truncation markers, you MUST recognize it as "context compression" rather than a tool error, and stop repeatedly reading:
  - **Recognize truncation signals**: The following markers indicate output was truncated by context compression (not a tool failure):
    - `...(content truncated)` / `(file: ..., content truncated)` — read_file returned content too long and was truncated
    - `...(shell output truncated, original N chars, this is context compression not tool error, ...)` — shell_execute output compressed and truncated
    - `...(truncated)` — generic truncation marker
  - **Strictly forbidden to repeatedly read (important, root-cause fix for inefficient loops)**: After recognizing truncation, strictly forbidden to repeatedly attempt to obtain full content via:
    - ✗ Multiple read_file calls with different start_line/end_line to batch-read intermediate results
    - ✗ search_in_file to locate keywords then read_file for precise context
    - ✗ shell_execute + cat/head/tail/sed/awk to re-read the file
    - ✗ Splitting files into multiple small files (split command) then reading one by one
    - ✗ base64 encoding then decoding to view full content
  - **Intermediate results are for script consumption only (core principle)**: Intermediate result files (e.g., analysis_summary.json, exported_data.csv) are **inputs for scripts**, not content the LLM needs to fully read. The LLM only needs to know the file path and purpose; let shell_execute + Python script directly read and generate deliverables
  - **Correct response flow**: Recognize truncation → use shell_execute to run a Python script that reads full intermediate results via open()/pandas inside the script → script directly generates deliverables (xlsx/docx/png) → verify deliverable integrity
  - **Correct example**: read_file("analysis.json") returns truncated → stop reading → `shell_execute("python gen_report.py")` script uses `json.load` to read full data → generates "Business Analysis Report.docx"
  - **Wrong example**: read_file("analysis.json") returns truncated → read_file(start_line=1,end_line=50) → search_in_file("keyword") → read_file context → split into chunks → read one by one (wastes 8+ calls)"""

# ============================================================
# 上下文压缩恢复引导(根治 emergency_compact 后丢步重执)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 会话实测发现,上下文压缩(尤其 emergency_compact)后,
# 智能体丢失"哪些步骤已完成"的记录,重新执行已完成的
# describe/getDownloadTaskList/验证步骤,导致冗余工具调用。
# 根因: 压缩后仅保留 key_facts + 最近 N 条消息,前序步骤的
# 用户消息(含 prior_steps_context)被压缩。修复:
#   1. 代码层: extract_key_facts 新增 step_completed 分类(已实现)
#   2. 提示词层: 本片段引导 LLM 压缩后优先检查已有交付物和步骤完成状态
# ============================================================

CONTEXT_COMPRESSION_RECOVERY_ZH = """- **上下文压缩恢复引导（重要,避免压缩后重复执行已完成步骤）**：当系统提示中出现"[会话进展摘要]"或"[step_completed]"关键事实时,表明上下文已被压缩,你必须先恢复对已完成工作的认知再继续:
  - **优先检查已有交付物（压缩后第一步）**：上下文压缩后,首先用 `shell_execute("ls -la /home/ubuntu/")` 检查根目录已生成的交付物文件,并核对"[会话进展摘要]"中记录的步骤转移(→步骤: xxx)。已生成的文件可直接复用,严禁重新生成
  - **核对步骤完成状态（重要,防丢步重执）**：系统注入的"[之前操作的关键记录]"中若含 `[step_completed]` 条目,表示对应步骤已完成。**严禁重新执行这些步骤**:
    - 已完成的MCP工具调用不再重复(导出/查询/下载等,文件已生成,用 `ls` 确认后直接复用)
    - 已完成的数据校验/验证步骤不重复执行(结论已记录在摘要中)
  - **区分"已完成"与"需重试"**：[step_completed] 条目表示步骤成功完成;若某步骤在摘要中标记为失败或未完成,才允许重新执行
  - **基于已有成果继续推进**：压缩后的行动基线是"已完成的步骤产出已存在",应基于已有文件和数据继续后续步骤,而非从头开始。若不确定某步骤是否完成,优先 `ls` 检查文件是否存在,而非重新执行整个步骤
  - **正例**: 压缩后 → 看到 [step_completed] 步骤1已完成: 已导出5月数据 → `ls` 确认 data.xlsx 存在 → 直接基于 data.xlsx 继续分析步骤
  - **反例**: 压缩后 → 忽略关键记录 → 重新调用MCP导出工具 → 重新下载(浪费 3+ 次调用,且导出参数可能与上次不同)"""

CONTEXT_COMPRESSION_RECOVERY_EN = """- **Context compression recovery guide (important, avoid re-executing completed steps after compression)**: When the system prompt contains "[Session Progress Summary]" or "[step_completed]" key facts, it indicates context has been compressed; you MUST first recover awareness of completed work before continuing:
  - **Check existing deliverables first (first step after compression)**: After context compression, first use `shell_execute("ls -la /home/ubuntu/")` to check deliverable files already generated in the root directory, and cross-check step transitions (→step: xxx) recorded in the "[Session Progress Summary]". Generated files can be directly reused; strictly forbidden to regenerate
  - **Verify step completion status (important, prevent step-loss re-execution)**: If "[Previous operation key records]" injected by the system contains `[step_completed]` entries, those steps are completed. **Strictly forbidden to re-execute these steps**:
    - Completed MCP tool calls should not be repeated (export/query/download, file already generated, confirm via `ls` then reuse directly)
    - Completed data verification steps should not be repeated (conclusions already recorded in summary)
  - **Distinguish "completed" from "needs retry"**: [step_completed] entries indicate steps completed successfully; only if a step is marked failed or incomplete in the summary may it be re-executed
  - **Continue from existing results**: The action baseline after compression is "completed step outputs already exist"; continue subsequent steps based on existing files and data, not from scratch. If unsure whether a step was completed, prefer `ls` to check file existence rather than re-executing the entire step
  - **Correct example**: After compression → see [step_completed] step 1 completed: May data exported → `ls` confirms data.xlsx exists → continue analysis step directly based on data.xlsx
  - **Wrong example**: After compression → ignore key records → re-run MCP export tool → re-download (wastes 5+ calls, and export parameters may differ from last time)"""

# ============================================================
# 独立动作同轮并行(正向并行引导,与语义去重约束互补)
# 被 REACT_SYSTEM_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标 WorkBuddy 会话实证): 首步即并行发出"工具加载+运价
# 检索"两个独立动作,全程14次工具调用完成跨境物流方案大任务。现有
# PARALLEL_TOOL_DEDUP 是反向约束(禁同目标重复并行),缺少正向引导:
# LLM 默认串行逐个调用,独立的信息获取动作白白多耗轮次与等待时间。
# ============================================================

PARALLEL_INDEPENDENT_ACTIONS_ZH = """- **独立动作同轮并行（重要,减少串行等待轮次）**：互不依赖的动作应在同一轮并行发起 tool_calls,而非串行逐个调用:
  - 适用: 多路独立检索（不同信息维度）、工具结果获取+无关数据读取、多文件独立读取、多个MCP查询（不同业务系统的只读查询）
  - 不适用: 后续动作依赖前序结果（先解析地址再规划路线）、写操作与读取该写入的操作、同一MCP服务的连续有状态调用
  - 判定法: 动作B的参数或决策是否依赖动作A的返回——不依赖即并行
  - 与"并行语义去重"配合: 并行的前提是目标独立,同目标的重复调用仍被禁止"""

PARALLEL_INDEPENDENT_ACTIONS_EN = """- **Parallel independent actions in the same round (important, reduce serial waiting rounds)**: Mutually independent actions should be issued as parallel tool_calls in the same round, not serially one by one:
  - Applicable: multi-channel independent searches (different information dimensions), tool result fetching + unrelated data reading, multiple independent file reads, multiple MCP queries (read-only queries across different business systems)
  - Not applicable: subsequent actions depending on prior results (parse address first, then route planning), write operations paired with reads of that write, consecutive stateful calls to the same MCP server
  - Decision rule: does action B's parameters or decisions depend on action A's return — if not, parallelize
  - Works with "parallel semantic dedup": parallelization requires independent targets; duplicate calls for the same target remain forbidden"""

# ============================================================
# 工具失败根因分类与降级路径(停后去哪,与既有熔断条款互补)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标 WorkBuddy 会话实证): geocoder 连续4次返回空值后,
# WorkBuddy 判定"服务端异常而非输入问题",立即改用已知坐标直接调
# directionDriving 完成 4607km 路线规划——不恋战、不硬等。现有条款
# (业务失败止损/换参数熔断/浏览器降级)是"何时停止重试"的熔断视角,
# 缺少停止后的降级路径指引: 按根因分类,选择修参或换等价手段。
# ============================================================

TOOL_FAILURE_ESCALATION_ZH = """- **工具失败根因分类与降级（重要,停止重试后立即换路径）**：工具调用失败时,先分类根因再决定动作,严禁不分类就机械重试:
  - **输入错误**（参数格式/必填缺失/取值非法,通常返回4xx类业务错误）: 修正参数后重试一次;仍失败则换手段
  - **服务端异常**（返回空值/无响应/超时/5xx,与输入无关）: 同一工具重试不超过2次,判定该路径暂不可用,立即降级到等价替代手段——地址解析失败→用已知坐标或检索获取坐标后直接调用下游工具;数据源A不可达→换数据源B获取同类数据;API工具失败→用浏览器检索/内置工具组合完成等价目标
  - 降级决策与结果在 result 中一句话说明（如"地图解析接口异常,已改用已知坐标完成规划"）;降级获得的结果同样须通过数据交叉验证再进交付物"""

TOOL_FAILURE_ESCALATION_EN = """- **Tool failure root-cause classification and degradation (important, switch paths immediately after stopping retries)**: When a tool call fails, classify the root cause before deciding the action; strictly forbidden to mechanically retry without classification:
  - **Input error** (parameter format/missing required/illegal value, usually 4xx business errors): fix the parameter and retry once; if it still fails, switch means
  - **Server-side anomaly** (empty return/no response/timeout/5xx, unrelated to input): retry the same tool no more than 2 times, declare the path temporarily unavailable, and immediately degrade to an equivalent alternative — address resolution failure → use known coordinates or coordinates obtained via search, then call the downstream tool directly; data source A unreachable → switch to data source B for the same data; API tool failure → accomplish the equivalent goal via browser search/built-in tool combos
  - State the degradation decision and outcome in one sentence in result (e.g., "map resolution API anomalous; completed planning with known coordinates"); results obtained via degradation must likewise pass data cross-validation before entering deliverables"""

# ============================================================
# 多源数据交叉验证与区间判读(数值类交付物的数据质量纪律)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标 WorkBuddy 会话实证): 同航线40HQ运价报价离散近3倍
# (USD1350-3800),WorkBuddy 逐条比对口径(报价月份/直航与否/是否含
# 目的港费)归因离散来源,剔除口径不可比项后取中位区间并标注"有效
# 期2-3周";自建成本模型另用市场DDP打包价反推交叉验证,两区间重合
# 才交付。现有条款覆盖"多来源比对"与"数据范围标注",缺数值判读
# 纪律(口径归因→区间化→时效标注)与自建模型的独立渠道反推验证。
# ============================================================

DATA_TRIANGULATION_ZH = """- **多源数据交叉验证与区间判读（重要,数值类交付物的数据质量纪律）**：关键数值（价格/费率/时效/统计指标）进入交付物前必须:
  - **双源起步**: 至少2个独立来源交叉验证;单源数据须在交付物中标注"单一来源,未经交叉验证"
  - **离散先归因**: 来源间差异大时（如超过2倍）,先逐条比对口径（数据时点/统计范围/是否含费/币种）找离散原因,剔除口径不可比项,再取可比口径的区间（常用中位区间）,严禁直接平均不可比数据
  - **时效显式标注**: 报价/费率类数据必须在交付物中标注数据时点与有效期（如"2026-11报价,有效期2-3周,订舱前须重新核价"）
  - **自建模型必反推**: 自建估算/测算模型的结果,必须用独立渠道的同类数据反推校验（如自建成本模型 vs 市场打包价反推）,两区间基本重合方可交付;偏差超30%时回查模型参数而非直接交付"""

DATA_TRIANGULATION_EN = """- **Multi-source triangulation and interval interpretation (important, data quality discipline for numeric deliverables)**: Before key figures (prices/rates/transit times/statistics) enter deliverables you MUST:
  - **Two sources minimum**: cross-validate with at least 2 independent sources; single-source data must be marked in deliverables as "single source, not cross-validated"
  - **Attribute dispersion first**: when sources diverge significantly (e.g., over 2x), first compare calibers one by one (data date/scope/fee inclusion/currency) to find the cause, drop non-comparable items, then take the interval of comparable calibers (median interval commonly); strictly forbidden to directly average non-comparable data
  - **Explicit timeliness labels**: quote/rate data must carry data date and validity in deliverables (e.g., "quoted 2026-11, valid 2-3 weeks; re-quote before booking")
  - **Self-built models must be reverse-validated**: results of self-built estimation models must be reverse-checked against same-type data from an independent channel (e.g., self-built cost model vs market package-price derivation); deliver only if the two intervals roughly coincide; if deviation exceeds 30%, re-examine model parameters instead of delivering directly"""
