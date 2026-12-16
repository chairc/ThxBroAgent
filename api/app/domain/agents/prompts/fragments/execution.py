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

"""执行类提示词片段：持久化、部分完成、异步决策、预算、工具选择与步骤措辞。"""

# ============================================================
# 数据持久化与批量完整性约束(交付质量执行增强)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 长会话中 LLM 常见交付质量问题:
# 1. 通过工具提取的数据仅在上下文中持有,未 write_file 落盘,
#  后续被上下文窗口截断丢失 → 数据即时持久化
# 2. 批量任务(导出N条/处理N个文件)部分完成(M<N)时误报完成 → 批量完整性验证
# 3. 将"已通过 browser/read_file 查看"误认为"已拥有" → viewed≠saved 区分
# 4. 迷路后返回正确页面的导航被误判为重复操作而拒绝执行 → 恢复导航豁免
# ============================================================

DATA_PERSISTENCE_ZH = """- **数据即时持久化（重要,避免数据丢失）**：通过工具（MCP/browser/read_file）提取的数据必须立即用 `write_file` 持久化到文件,严禁仅在上下文中持有而未落盘。上下文窗口有限,未持久化的数据可能在长会话中被截断或丢失。
- **批量任务完整性验证（重要,避免部分交付）**：批量任务（如逐条导出 N 条数据、逐个处理 N 个文件）完成时,必须验证已持久化的数量等于目标总数(N)。仅 M<N 时严禁声明完成,必须继续处理剩余项或明确告知用户部分完成的数量与原因。
- **中断前必须交付已有成果（重要,避免 0 附件）**：会话因超时、预算耗尽、异常等原因即将中断时,**必须将已生成的所有文件(图表、数据表、部分报告、中间产物)作为附件交付给用户**,并在最终消息中说明:已完成的内容、未完成的内容、中断原因、后续建议。**严禁 0 附件结束会话**——即使主报告未生成,也必须交付已生成的图表、数据表等部分成果,让用户能基于已有成果继续工作。
- **"已查看" ≠ "已保存"**：通过 browser/read_file 查看到的数据不算"已拥有",必须 write_file 落盘后才算"已保存"。重复执行检查时区分:已保存的数据直接复用,未保存的数据必须重新提取并持久化。
- **恢复导航不算重复操作**：在浏览器中迷路后返回正确页面的导航操作不算"重复操作",不受"避免重复操作"约束限制。重复操作指对同一目标重复执行相同动作而无新结果。"""

DATA_PERSISTENCE_EN = """- **Data immediate persistence (important, avoid data loss)**: Data extracted via tools (MCP/browser/read_file) must be immediately persisted to a file via `write_file`; never hold data only in context without saving it to disk. The context window is limited; unpersisted data may be truncated or lost in long sessions.
- **Batch task completeness verification (important, avoid partial delivery)**: When completing batch tasks (e.g., exporting N records one by one, processing N files), you must verify that the persisted count equals the target total (N). When only M<N, it is strictly forbidden to declare completion; you must continue processing remaining items or explicitly inform the user of the partial completion count and reason.
- **Must deliver existing results before interruption (important, avoid 0 attachments)**: When the session is about to be interrupted due to timeout, budget exhaustion, exception, etc., **you MUST deliver all generated files (charts, data tables, partial reports, intermediate products) as attachments to the user**, and explain in the final message: completed content, incomplete content, interruption reason, follow-up suggestions. **Strictly forbidden to end a session with 0 attachments** — even if the main report is not generated, you must deliver generated charts, data tables, and other partial results so the user can continue working based on existing results.
- **"Viewed" is not "Saved"**: Data viewed via browser/read_file is not "owned"; it is only "saved" after write_file persists it to disk. When checking for duplicate operations, distinguish: saved data can be directly reused; unsaved data must be re-extracted and persisted.
- **Recovery navigation is not a repeated operation**: Navigation to return to the correct page after getting lost in the browser is not a "repeated operation" and is not subject to the "avoid repeated operations" constraint. Repeated operations refer to executing the same action on the same target without new results."""

# ============================================================
# 部分完成判断原则(UPDATE_PLAN_PROMPT 专用)
# 防止 LLM 将部分完成误判为完整完成,导致后续步骤被删除
# ============================================================

PARTIAL_COMPLETION_PRINCIPLE_ZH = """- **部分完成 ≠ 完整完成（重要,防止误删后续步骤）**：当步骤目标是产出 N 项结果(如 N 条数据、N 个文件、N 个章节)但仅完成 M 项(M<N)时,该步骤不算完成,不得删除或跳过后续依赖该步骤的步骤。必须在步骤描述中明确剩余项的处理方式(继续处理/分批交付/向用户说明部分完成原因)。"""

PARTIAL_COMPLETION_PRINCIPLE_EN = """- **Partial completion is not full completion (important, prevent premature step deletion)**: When a step's goal is to produce N items (e.g., N records, N files, N chapters) but only M items are completed (M<N), the step is not considered complete; do not delete or skip subsequent steps that depend on it. You must explicitly state in the step description how remaining items will be handled (continue processing / partial delivery / inform user of the partial completion reason)."""

# ============================================================
# 异步任务处理决策树(消除 react.py/system.py/mcp.py 三处 sleep 矛盾)
# 被 REACT_SYSTEM_PROMPT(ZH/EN)引用;system.py mcp_rules 简化引用本决策树场景B
# 修改时只需改此处,ZH/EN 同步更新
# 与 mcp.py 运行时机制对齐: 后台轮询上限 10 次,退避序列 60/120/180s
# ============================================================

ASYNC_TASK_DECISION_TREE_ZH = """- **异步任务处理决策树（重要,避免会话超时,按场景选择策略）**：
  - **场景A:长耗时Shell命令(>30s,如编译/大文件下载/LibreOffice转换/数据处理脚本)**：
  - **必须使用** `shell_execute(async_mode=true)` 启动,立即返回 task_id 不阻塞
  - **必须使用** `task_wait(task_id, timeout=300)` 阻塞等待完成,**期间不消耗LLM token**
  - 示例: shell_execute(command="python long_task.py", async_mode=true) → 返回 task_id;task_wait(task_id="shell_xxx", timeout=300) → 阻塞等待,完成后返回执行结果
  - **严禁** 对 Shell 长耗时命令使用 `sleep N` 同步等待(浪费LLM token且阻塞会话)
  - **task_wait 超时处理约束(重要,避免回退sleep轮询)**: task_wait 返回"等待超时"时,表示任务仍在执行中(非失败)。**必须继续调用 `task_wait(task_id, timeout=300)` 等待**,不得回退到 `sleep N` 轮询或 `shell_read_output` 反复检查。大文件下载等场景可能需要多次 task_wait(每次300秒),累计等待10-20分钟属正常。仅当连续3次 task_wait 超时(累计15分钟)仍无结果时,才用**同步 `shell_execute` 轻量检查一次产物进度**(如 `ls -la` 查看输出文件大小是否变化),然后继续 task_wait;**确认任务僵死**(多轮超时且产物文件无进展)时,用 `task_cancel(task_id)` 放弃该任务并更换方案,严禁无限干等。
  - **场景B:MCP异步任务(MCP工具返回"任务已提交/异步处理中/pending"状态,或同步调用超时/失败),按场景分两类**：
  - **B1:同步超时自动转异步**(MCP工具同步调用超时后,系统自动启动后台轮询任务):
  - 同步调用MCP工具超时(>120s)时,系统自动转异步,返回task_id
  - **必须使用** `task_wait(task_id, timeout=300)` 阻塞等待完成,**期间不消耗LLM token**
  - 后台自动按递增退避(60s/120s/180s)轮询查询任务状态,最多10次
  - 超过10次仍未完成,基于已有数据推进任务或向用户报告进度与等待原因
  - **严禁** 对超时的MCP工具使用 `shell_execute(sleep N)` 轮询(浪费LLM token且阻塞会话)
  - **task_wait 完成后行为约束(重要,避免回退轮询)**: task_wait 返回成功表示异步任务已完成,直接使用返回结果(含下载链接/文件路径/任务状态)。**严禁** 在 task_wait 完成后回退到 `getDownloadTaskList` + `sleep N` 轮询确认下载状态。如需确认下载文件就绪状态,最多调用查询工具1次;状态为"已完成/成功"直接用 `shell_execute(wget/curl)` 下载,状态为"处理中"使用 `task_wait` 继续等待(而非 sleep 轮询)
  - **B2:业务系统异步导出**(如 mcp_xxx_export,提交后用 getDownloadTaskList 轮询查询状态):
  - ⚠️ **退避序列强制: 30→30→60→120→180递增,严禁固定sleep 60**
  - 调用导出工具提交任务(返回"任务已提交/异步处理中")
  - 用对应的查询工具(如 `mcp_xxx_getDownloadTaskList`)查询任务状态(**推荐不传status查询所有状态**,或按fileName精确查询目标任务,严禁仅传status=0)
  - 状态为"处理中"时,用 `shell_execute(sleep N)` 等待后重新查询,N按上述序列递增,最多轮询5次
  - 超过5次仍未完成,基于已有数据推进任务或向用户报告进度与等待原因
  - 状态为"已完成/成功"直接用 `shell_execute(curl -L -o <本地路径> "<下载URL>")` 下载
  - **同步调用超时/失败时(尤其导出/生成/下载类工具)**: 超时后系统自动转异步(B1),用task_wait等待;若未超时但返回失败,检查参数后重试或改用替代方案
  - **严禁** 用 `browser_wait` 等待MCP异步任务(browser_wait仅用于浏览器DOM渲染,详见 <browser_rules>)
  - **场景C:[系统提示]标记触发**: 当MCP工具返回结果末尾出现 `[系统提示]` 标记时,必须按提示中的等待时间执行sleep或停止轮询
  - **通用约束**: 场景 A 必须使用 async_mode=true + task_wait;B1 同步超时自动转异步后用 task_wait;B2 业务导出按指数退避(30→30→60→120→180) sleep 轮询,严禁固定重复同一时长(沙箱主动推送通知为长期规划,当前由API层轮询模拟)"""

ASYNC_TASK_DECISION_TREE_EN = """- **Async task processing decision tree (important, avoid session timeout, select strategy by scenario)**:
  - **Scenario A: Long-running Shell command (>30s, e.g., compilation/large file download/LibreOffice conversion/data processing script)**:
  - **Must use** `shell_execute(async_mode=true)` to start, immediately returns task_id without blocking
  - **Must use** `task_wait(task_id, timeout=300)` to block and wait for completion, **without consuming LLM token**
  - Example: shell_execute(command="python long_task.py", async_mode=true) → returns task_id; task_wait(task_id="shell_xxx", timeout=300) → blocks and waits, returns execution result after completion
  - **Strictly forbidden** to use `sleep N` synchronous wait for long-running Shell commands (wastes LLM token and blocks session)
  - **task_wait timeout handling constraint (important, avoid fallback to sleep polling)**: When task_wait returns "timeout", the task is still running (not failed). **Must continue calling `task_wait(task_id, timeout=300)` to wait**; do not fall back to `sleep N` polling or repeated `shell_read_output` checks. Large file downloads may require multiple task_wait calls (300s each), with cumulative waits of 10-20 minutes being normal. Only after 3 consecutive task_wait timeouts (15 minutes total) with no result, use a **synchronous lightweight `shell_execute` check of artifact progress** (e.g., `ls -la` to see whether the output file size changes), then resume task_wait; when the task is **confirmed dead** (multiple timeouts with no artifact progress), abandon it via `task_cancel(task_id)` and switch strategy — strictly forbidden to wait indefinitely.
  - **Scenario B: MCP async task (MCP tool returns "task submitted/processing asynchronously/pending" status, or sync call times out/fails), split into two types**:
  - **B1: Sync timeout auto-async** (after MCP tool sync call times out, system auto-starts background polling task):
  - When sync call to MCP tool times out (>120s), system auto-converts to async, returns task_id
  - **Must use** `task_wait(task_id, timeout=300)` to block and wait for completion, **without consuming LLM token**
  - Backend automatically polls task status with incremental backoff (60s/120s/180s), max 10 attempts
  - If still incomplete after 10 attempts, advance task based on existing data or report progress and waiting reason to user
  - **Strictly forbidden** to use `shell_execute(sleep N)` to poll timed-out MCP tools (wastes LLM token and blocks session)
  - **task_wait completion behavior constraint (important, avoid fallback polling)**: When task_wait returns success, the async task is complete; directly use the returned result (including download link/file path/task status). **Strictly forbidden** to fall back to `getDownloadTaskList` + `sleep N` polling to confirm download status after task_wait completes. If you need to confirm download file readiness, call the query tool at most once; if status is "completed/success", download directly with `shell_execute(wget/curl)`; if "processing", use `task_wait` to continue waiting (not sleep polling)
  - **B2: Business system async export** (e.g., mcp_xxx_export, submit then poll via getDownloadTaskList):
  - ⚠️ **Backoff sequence mandatory: 60→120→180→180→180 increment, strictly forbidden fixed sleep 60**
  - Call the export tool to submit the task (returns "task submitted/processing asynchronously")
  - Query task status via the corresponding query tool (e.g., `mcp_xxx_getDownloadTaskList`) (**recommend not passing status to query all states**, or query by fileName, strictly forbidden to only pass status=0)
  - When status is "processing", use `shell_execute(sleep N)` to wait then re-query, N increments per the above sequence, max 5 polling attempts
  - If still incomplete after 5 attempts, advance task based on existing data or report progress and waiting reason to user
  - When status is "completed/success", download directly with `shell_execute(curl -L -o <local_path> "<download_URL>")`
  - **When sync call times out/fails (especially export/generation/download tools)**: After timeout, system auto-converts to async (B1), use task_wait to wait; if not timed out but returns failure, check parameters and retry or use alternative strategy
  - **Strictly forbidden** to use `browser_wait` for MCP async tasks (browser_wait is only for browser DOM rendering, see <browser_rules>)
  - **Scenario C: [系统提示] marker trigger**: When `[系统提示]` marker appears at the end of MCP tool result, must execute sleep for the duration specified in the hint or stop polling
  - **General constraint**: Scenario A must use async_mode=true + task_wait; B1 uses task_wait after sync timeout auto-async; B2 business export uses exponential backoff (60→120→180→180→180) sleep polling, strictly forbidden to repeat the same duration (sandbox proactive push notification is a long-term plan, currently simulated by API-layer polling)"""

# ============================================================
# 预算超限响应策略(引导 LLM 在预算超限后立即切换策略)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: budget_tracker 机制已正确拦截超限调用(75%告警+100%硬拦截),
# 但 LLM 在收到"调用次数已达上限"错误后仍继续尝试调用同一工具 4-5 次,
# 每次重试浪费一轮 LLM token 且无法获得新结果。本片段在 prompt 层引导
# LLM 收到预算超限错误后立即停止调用并切换策略。
# ============================================================

BUDGET_EXCEEDED_STRATEGY_ZH = """- **预算超限响应策略（重要,避免无效重试浪费token）**：当工具返回"调用次数已达上限"错误时,必须立即停止调用该工具,严禁继续重试。应基于已有结果综合分析,或切换到错误消息中建议的替代策略(如 browser_navigate 超限后基于已访问页面内容综合分析、browser_scroll_down 滚动当前页面查看更多、或用已知 URL 直达目标页面)。每次对已超限工具的重试都浪费一轮 LLM token 且无法获得新结果。"""

BUDGET_EXCEEDED_STRATEGY_EN = """- **Budget exceeded response strategy (important, avoid wasted retries consuming tokens)**: When a tool returns a "call limit reached" error, you must immediately stop calling that tool; strictly forbidden to retry. You should synthesize analysis based on existing results, or switch to the alternative strategy suggested in the error message (e.g., after browser_navigate limit reached, synthesize from already visited pages, use browser_scroll_down to view more content, or navigate directly to known URLs). Each retry of an exhausted tool wastes a round of LLM token and cannot produce new results."""

# ============================================================
# 工具选择与文件下载引导(根治 LLM 工具选择困惑)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: E2E 发现 LLM 存在 3 类困惑:
# 1. 对内置工具(shell_execute/write_file 等)不知直接可用,试图寻找替代
# 2. 使用 browser_navigate 访问 OSS 文件下载 URL(.xlsx),7 次无效访问,
#  应使用 shell_execute + curl -L -o 下载
# 3. download_data.py 执行失败后,不检查错误日志,陷入困惑循环导致会话连续超时
# ============================================================

TOOL_SELECTION_GUIDE_ZH = """- **内置工具优先原则（重要）**：shell_execute、write_file、read_file、search_in_file、search_web、browser_navigate 是系统内置工具,直接可用。MCP 工具(以`mcp_`前缀标识)仅用于外部系统接口调用（如 mcp_xxx_export 业务系统导出）或专业领域能力（如多模态视觉理解）。当需要执行命令、下载文件、读写文件时,直接使用对应的内置工具。
- **网络搜索引导（重要）**：需要搜索网络信息时首选 `search_web` 工具(只传2-4个核心关键词),一次调用返回结果摘要与链接;需要引用原文/核对细节时传 fetch_content=true 一次拿正文,无需再用浏览器打开页面。search_web 不可用、预算用尽或需要交互(验证码/登录/JS渲染页)时,再走浏览器百度检索 `https://www.baidu.com/s?wd=<URL编码的关键词>`。
- **文件下载约束（重要,避免误用浏览器）**：下载网络文件（OSS/HTTP/HTTPS URL 指向的 .xlsx/.docx/.pdf/.zip 等二进制文件）**必须使用 `shell_execute` + `curl -L -o <本地路径> "<URL>"` 或 `wget -O <本地路径> "<URL>"`**。**严禁用 `browser_navigate` 访问文件下载 URL** — 浏览器无法下载二进制文件,只会渲染乱码或触发下载对话框,浪费 token 且无法获取文件内容。
  - 正确示例：`shell_execute(command='curl -L -o /home/ubuntu/data.xlsx "https://oss.example.com/xxx.xlsx"')`
  - 错误示例：`browser_navigate(url="https://oss.example.com/xxx.xlsx")` — 严禁这样操作
- **同内容重复写入禁令（重要,根治重复循环）**：**严禁对同一文件以完全相同的内容重复调用 `write_file`** — 文件写入成功后即为目标状态,重复写入无新结果且浪费轮次(系统会短路重复写入并提示)。需要更新文件时用 `replace_in_file` 修改变化部分;确认文件状态用 `read_file`/`ls` 检查而非重写整个文件;步骤完成后直接返回结果推进下一步。
- **工具失败恢复策略（重要,避免困惑循环）**：内置工具执行失败时,**必须检查错误输出并修复命令/脚本**,而非寻找替代工具。具体策略：
  - shell_execute 失败 → 读取 stderr 错误信息,修复命令参数或脚本逻辑后重试
  - Python 脚本失败 → 检查 traceback,修复代码错误后重新执行
  - 文件下载失败 → 检查 URL 有效性/网络连通性,更换 curl/wget 重试
  - **严禁** 因内置工具失败而反复重试相同调用（会导致循环）"""

TOOL_SELECTION_GUIDE_EN = """- **Built-in tool priority principle (important, avoid redundant MCP searches)**: shell_execute, write_file, read_file, search_in_file, search_web, browser_navigate are built-in tools, directly available. MCP tools (identified by `mcp_` prefix) are only for external system API calls (e.g., mcp_xxx_export business system export) or professional domain capabilities (e.g., multimodal visual understanding). When you need to execute commands, download files, or read/write files, directly use the corresponding built-in tools.
- **Web search guidance (important)**: When web information is needed, prefer the `search_web` tool (pass only 2-4 core keywords); one call returns result summaries and links; pass fetch_content=true to get full text in the same call — no browser needed. Fall back to Baidu search via `https://www.baidu.com/s?wd=<URL-encoded keywords>` only when search_web is unavailable, its budget is exhausted, or interaction (captcha/login/JS-rendered pages) is required.
- **File download constraint (important, avoid browser misuse)**: Downloading network files (binary files like .xlsx/.docx/.pdf/.zip pointed to by OSS/HTTP/HTTPS URLs) **must use `shell_execute` + `curl -L -o <local_path> "<URL>"` or `wget -O <local_path> "<URL>"`**. **Strictly forbidden to use `browser_navigate` to access file download URLs** — browsers cannot download binary files; they only render garbled content or trigger download dialogs, wasting tokens without obtaining file content.
  - Correct example: `shell_execute(command='curl -L -o /home/ubuntu/data.xlsx "https://oss.example.com/xxx.xlsx"')`
  - Wrong example: `browser_navigate(url="https://oss.example.com/xxx.xlsx")` — strictly forbidden
- **Same-content duplicate write prohibition (important, root-cause fix for repeat loops)**: **Strictly forbidden to repeatedly call `write_file` on the same file with identical content** — once a write succeeds, the file is in target state; repeated writes yield no new result and waste rounds (the system short-circuits duplicate writes with a notice). To update a file, use `replace_in_file` to modify changed parts; to verify file state, use `read_file`/`ls` instead of rewriting the whole file; after a step completes, return the result and advance to the next step directly.
- **Tool failure recovery strategy (important, avoid confusion loops)**: When built-in tools fail, **you must check error output and fix the command/script**, rather than searching MCP tools for alternatives. Specific strategies:
  - shell_execute failure → read stderr error message, fix command parameters or script logic, then retry
  - Python script failure → check traceback, fix code errors, then re-execute
  - File download failure → check URL validity/network connectivity, switch between curl/wget and retry
  - **Strictly forbidden** to search for MCP alternatives when built-in tools fail (built-in tools cover all basic capabilities)"""

# ============================================================
# 内置编程能力白名单(根治文档生成被误判为MCP专业能力)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 步骤"使用docx技能生成专业的深度研究报告"
# 被AI误判为"专业领域能力"需MCP搜索,实际python-docx是沙箱预装库。
# 根因: "专业领域能力"定义模糊,未排除编程/库能力。
# 修复: 显式列出内置编程能力白名单,明确这些能力走shell_execute,严禁MCP搜索。
# ============================================================

BUILT_IN_CAPABILITY_ZH = """- **内置编程能力白名单（重要,以下能力非MCP专业能力）**：以下能力均通过沙箱预装Python库 + shell_execute 实现,属于内置工具能力,**不是MCP专业领域能力**,无需使用MCP工具,也**无需pip安装(已预装,严禁重装/降级指定版本,浪费等待且污染环境)**:
  - 文档生成: docx(python-docx)、xlsx(openpyxl)、pptx(python-pptx)、pdf(reportlab/pdfplumber)
  - 数据处理: pandas、numpy、scipy、scikit-learn
  - 可视化: matplotlib、seaborn
  - 图像处理: Pillow、opencv(cv2)、rembg(人像抠图/背景移除,模型文件首次使用需联网下载)、onnxruntime、rapidocr(OCR)
  - 网络请求: requests、beautifulsoup4
  - 上述能力的"专业性"来自Python库,不依赖外部系统接口,直接用shell_execute编写Python脚本完成"""

BUILT_IN_CAPABILITY_EN = """- **Built-in programming capability whitelist (important, no MCP tools needed for the following capabilities)**: The following capabilities are implemented via sandbox pre-installed Python libraries + shell_execute, and are built-in tool capabilities, **NOT MCP professional domain capabilities**; no need to use MCP tools, and **no pip install needed either (already pre-installed; strictly forbidden to reinstall/downgrade to a specific version — wastes waiting time and pollutes the environment)**:
  - Document generation: docx (python-docx), xlsx (openpyxl), pptx (python-pptx), pdf (reportlab/pdfplumber)
  - Data processing: pandas, numpy, scipy, scikit-learn
  - Visualization: matplotlib, seaborn
  - Image processing: Pillow, opencv (cv2), rembg (portrait matting/background removal; model files require online download on first use), onnxruntime, rapidocr (OCR)
  - Network requests: requests, beautifulsoup4
  - The "professionalism" of these capabilities comes from Python libraries, does not depend on external system APIs, and is completed directly via shell_execute writing Python scripts"""

# ============================================================
# 步骤描述措辞约束(根治规划层"使用XX技能"误导性表述)
# 被 PLANNER_SYSTEM_PROMPT 引用(ZH/EN)
#
# 设计动机: planner生成步骤"使用docx技能生成专业的深度研究报告",
# 执行者误判"技能"为MCP专业能力,发起冗余的MCP工具调用。
# 根因: 规划层未约束步骤描述措辞,允许"使用XX技能"这种模糊表述。
# 修复: 强制步骤描述对内置能力使用具体库名(python-docx/openpyxl等),
# 严禁"使用XX技能"表述,从源头消除执行者的MCP调用困惑。
# ============================================================

STEP_WORDING_GUIDE_ZH = """- **步骤描述措辞约束（重要,避免执行者MCP搜索困惑）**：步骤描述涉及内置编程能力（文档生成/数据处理/可视化/图像处理等）时,必须使用具体库名 + 实现方式,严禁使用"使用XX技能"这种模糊表述。
  - 正例: "用 python-docx 生成经营分析报告.docx"、"用 openpyxl 将统计数据写入 xlsx"、"用 matplotlib 绘制趋势图"、"用 pandas 清洗并分析业务数据"
  - 反例: "使用 docx 技能生成报告"、"使用 excel 技能处理数据"、"使用 pdf 技能提取文本" — "技能"表述会让执行者误判为MCP专业能力,发起冗余的MCP工具调用
  - 内置能力清单: docx(python-docx)、xlsx(openpyxl)、pptx(python-pptx)、pdf(reportlab/pdfplumber)、数据处理(pandas/numpy)、可视化(matplotlib/seaborn)、图像处理(Pillow)
  - MCP能力表述: 仅外部系统接口(如"使用 mcp_xxx_export 导出数据")或专业领域能力(如"使用视觉理解 MCP 工具识别图片")才在步骤中引用MCP工具名"""

STEP_WORDING_GUIDE_EN = """- **Step description wording constraint (important, avoid executor MCP confusion)**: When step descriptions involve built-in programming capabilities (document generation/data processing/visualization/image processing, etc.), you must use specific library names + implementation method; strictly forbidden to use vague expressions like "use XX skill".
  - Correct: "use python-docx to generate Business Analysis Report.docx", "use openpyxl to write statistics to xlsx", "use matplotlib to draw trend charts", "use pandas to clean and analyze business data"
  - Wrong: "use the docx skill to generate a report", "use the excel skill to process data", "use the pdf skill to extract text" — "skill" expressions cause the executor to misjudge them as MCP professional capabilities and initiate redundant MCP tool calls
  - Built-in capability list: docx (python-docx), xlsx (openpyxl), pptx (python-pptx), pdf (reportlab/pdfplumber), data processing (pandas/numpy), visualization (matplotlib/seaborn), image processing (Pillow)
  - MCP capability expression: Only external system APIs (e.g., "use mcp_xxx_export to export data") or professional domain capabilities (e.g., "use visual understanding MCP tool to recognize images") should reference MCP tool names in steps"""

# ============================================================
# 中间产物持久化与复用声明(规划层跨步骤衔接确定性)
# 被 PLANNER_SYSTEM_PROMPT / UPDATE_PLAN_PROMPT 引用(仅CN,
# planner提示词体系为中文单语,与STEP_WORDING_GUIDE同区放置)
#
# 设计动机(会话a054c487实证): planner自发在步骤3描述中引用
# 步骤2持久化的中间产物路径(workspace/existing_order_ids.json),
# 使update_plan修订精准衔接——该良好行为未固化为规则,跨会话不稳定。
# 固化价值: 跨步骤中间数据(集合/索引/映射)落盘为文件而非仅存上下文,
# ①上下文压缩后执行者仍可从文件恢复状态 ②避免重复计算
# ③计划修订时后续步骤可精准引用产物路径衔接
# ============================================================

INTERMEDIATE_ARTIFACT_REUSE_ZH = """- **中间产物持久化与复用声明（重要,跨步骤衔接确定性）**：步骤间传递的中间数据（ID集合/索引/键值映射/清洗结果等）必须落盘为文件而非仅存于上下文,并在步骤描述中声明路径:
  - 产出步骤描述写明持久化动作与路径,如"...并将ID集合持久化到 workspace/cached_ids.json"
  - 消费步骤描述显式引用该路径,如"读取 workspace/cached_ids.json 构建命中判断"
  - 中间产物统一存放 workspace/ 目录(严禁放 /home/ubuntu/ 根目录,防污染交付扫描)
  - 严禁消费步骤含糊表述"使用前序步骤的结果"(上下文压缩后不可恢复),必须落到具体文件路径"""

INTERMEDIATE_ARTIFACT_REUSE_EN = """- **Persist and declare intermediate artifacts (important, deterministic hand-off between steps)**: Intermediate data passed between steps (ID sets / indexes / key-value maps / cleaned results, etc.) MUST be written to files instead of living only in context, and the step description MUST declare the path:
  - Producer steps state the persistence action and path, e.g. "...and persist the ID set to workspace/cached_ids.json"
  - Consumer steps explicitly reference that path, e.g. "read workspace/cached_ids.json to build the hit check"
  - Store intermediate artifacts under workspace/ (NEVER in /home/ubuntu/ root, to avoid polluting deliverable scanning)
  - NEVER let a consumer step vaguely say "use the result of the previous step" (unrecoverable after context compaction); reference a concrete file path"""

# ============================================================
# 脚本合并原则(引导 LLM 合并批量同类操作,降低 shell_execute 调用频次)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# ============================================================

SCRIPT_CONSOLIDATION_ZH = """- **脚本合并原则（重要,减少 shell_execute 调用次数,节省 LLM token）**：批量同类操作**必须合并为单次 shell_execute 调用**,在 Python 脚本内用循环完成,而非每次操作单独调用 shell_execute。
  - 正例: 单个 Python 脚本用 for 循环将 N 个工作表写入同一个 xlsx 文件(`shell_execute` 调用 1 次)
  - 反例: 对每个工作表分别调用 shell_execute 写入(`shell_execute` 调用 N 次,浪费 N 轮 LLM token)
  - 适用场景: 多工作表 Excel 生成、多文件批量下载、多图表批量生成、多数据集批量导出
  - **数据分析全流程脚本化（关键,根治 shell_execute 过多）**：数据分析任务的清洗+分析+可视化+文件生成环节**必须合并为单个 Python 脚本**,通过 `shell_execute(command="python3 analysis.py")` 一次调用完成,而非逐步用 shell_execute 执行清洗脚本、分析脚本、绘图脚本、写文件脚本。
  - 正例: 单个 analysis.py 完成数据读取→清洗→统计分析→matplotlib 绘图→openpyxl 写 xlsx→python-docx 写 docx(`shell_execute` 调用 1 次)
  - 反例: 分别调用 shell_execute 执行 clean.py、analyze.py、plot.py、write_xlsx.py、write_docx.py(`shell_execute` 调用 5+ 次,浪费 5+ 轮 LLM token,且易超时)
  - 判断标准: 当一个步骤涉及 2 个及以上文件生成操作时,必须合并为单脚本
  - 边界约束: 异类操作(如下载+解析+写入)应分离为独立步骤;单脚本超过 200 行时应拆分为多个脚本以提高可维护性;合并后必须用 py_compile 校验语法
  - **批量重任务样本先行（重要,避免全量返工）**: 批量文件处理(下载/OCR/解析/格式转换)必须先用 2-3 个样本跑通全流程验证脚本,确认输出正确后再全量执行——严禁直接全量跑,失败后整批返工
  - **沙箱资源限流（重要,避免资源耗尽试错循环）**: 沙箱资源有限,批量下载/OCR/图像处理的并发必须限制(线程/进程数 ≤3);出现"resource unavailable/too many threads"类错误时降低并发重试而非换方案重写(生产dc7da3df实锤:多线程资源耗尽后LLM反复换方案耗时)"""

SCRIPT_CONSOLIDATION_EN = """- **Script consolidation principle (important, reduce shell_execute call count, save LLM tokens)**: Batch homogeneous operations **must be consolidated into a single shell_execute call**, completed via loops within a Python script, rather than calling shell_execute separately for each operation.
  - Correct: A single Python script uses a for loop to write N worksheets into one xlsx file (`shell_execute` called 1 time)
  - Wrong: Calling shell_execute separately for each worksheet (`shell_execute` called N times, wasting N rounds of LLM tokens)
  - Applicable scenarios: Multi-worksheet Excel generation, multi-file batch download, multi-chart batch generation, multi-dataset batch export
  - **Data analysis full-pipeline scripting (critical, fix excessive shell_execute calls)**: The cleaning + analysis + visualization + file generation phases of data analysis tasks **must be consolidated into a single Python script**, completed via `shell_execute(command="python3 analysis.py")` in one call, rather than incrementally calling shell_execute for cleaning scripts, analysis scripts, plotting scripts, and file-writing scripts.
  - Correct: A single analysis.py completes data reading -> cleaning -> statistical analysis -> matplotlib plotting -> openpyxl writing xlsx -> python-docx writing docx (`shell_execute` called 1 time)
  - Wrong: Separately calling shell_execute to run clean.py, analyze.py, plot.py, write_xlsx.py, write_docx.py (`shell_execute` called 5+ times, wasting 5+ rounds of LLM tokens, prone to timeout)
  - Judgment criteria: When a step involves 2 or more file generation operations, it must be consolidated into a single script
  - Boundary constraints: Heterogeneous operations (e.g., download+parse+write) should be separated into independent steps; a single script exceeding 200 lines should be split into multiple scripts for maintainability; after consolidation, py_compile must be used to validate syntax
  - **Sample-first for heavy batch tasks (important, avoid full-batch rework)**: batch file processing (download/OCR/parse/format conversion) must first validate the script end-to-end with 2-3 samples, confirming correct output before full-batch execution — strictly forbidden to run the full batch directly and rework everything on failure
  - **Sandbox resource throttling (important, avoid resource-exhaustion trial loops)**: sandbox resources are limited; batch download/OCR/image-processing concurrency must be capped (threads/processes ≤3); on "resource unavailable / too many threads" errors, lower the concurrency and retry rather than rewriting with a different approach"""

# ============================================================
# 软件开发任务质量规范(代码类交付对齐文档类交付的质量标准)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改一处,ZH/EN 同步更新;规划侧配套约束见
# planner.py CREATE_PLAN_PROMPT "软件开发任务规划完整性"
#
# 设计动机: 现有提示词体系围绕办公文档交付构建了完整质量规范
# (格式/自检/红线),但代码/工程类交付缺乏同等约束,实测典型问题:
# 1. 凭记忆/猜测假设数据结构与字段名,未读真实数据即动手(返工根因)
# 2. 只写不跑,代码未实际执行验证就声称完成(交付欺诈)
# 3. 顺手重构/修改无关代码,破坏工程既有能力
# 4. 缺少异常处理与单元测试,失败时无从定位
# 修复: 对齐业界标杆编程智能体(WorkBuddy等)工程方法论——
# 数据先行/按方案落地/贴合既有架构/写完必验/最小改动/交付说明
# 增补(对标WorkBuddy四原则/TRAE Work证据链纪律): 断言溯源(任何断言
# 来自刚执行的工具输出)/事实推断假设三分/以结果为准/取证优先问询兜底
# ============================================================

SOFTWARE_DEV_QUALITY_ZH = """- **软件开发任务质量规范（重要,代码交付与文档交付同标准）**：任务涉及编写或修改代码(数据脚本/批量工具/多文件工程)时,必须按软件工程标准执行:
  - **基于实际数据干活（⚠️强制,严禁凭空假设）**：动手前必须先用工具读取真实的代码/数据/配置(read_file/search_in_file/shell_execute),基于实际内容设计实现;**任何断言(文件内容/数据格式/报错原因/测试结果)必须来自刚执行的工具输出,而非训练记忆或想象**,读不到就先探查(ls/file/目录结构),严禁凭记忆或猜测编造
  - **事实/推断/假设分开表述（重要,关键推测先验证再依赖）**：结论与result中的陈述区分三类——事实(工具输出已验证)/推断(由事实推导,注明依据)/假设(未验证,标注待验证);关键假设必须先经工具验证再作为实现依据;无法用工具取证且影响实现方向的不确定,用 message_ask_user 向用户确认(取证优先、问询兜底,与自主执行原则不冲突——能靠工具消除的不确定严禁问用户);全部为已验证事实时直接陈述,无需标注(避免表述开销)
  - **按方案落地实现**：严格按任务计划与既定方案的步骤和目标实现,严禁擅自偏离或扩大范围;执行中发现方案与实际不符时,基于实际数据修正实现并在结果中说明偏差与原因,而非硬套方案
  - **贴合既有架构与风格**：修改已有工程时,先读懂现有目录结构/分层与命名风格,新增代码沿用既有约定;命名语义化(见名知义)、风格统一、逻辑简洁、注释精简(只解释为什么,不复述是什么);优先复用既有函数,职责单一、避免重复实现,保障可读性/可维护性/可扩展性
  - **异常处理完善**：外部输入/文件IO/网络请求/数据解析等易错路径必须显式处理异常,失败信息带上下文(出错的输入/原因/位置)便于定位;严禁裸 except 吞错
  - **实现完成必须验证,以结果为准（⚠️强制,写完≠完成）**：代码写完必须实际运行验证——执行脚本/运行测试/用真实数据走通主流程,结果符合预期才算完成;**实际结果与预期不符时,以实际结果为准**:排查原因、修正后重新验证,严禁无视失败输出仍宣称成功;核心业务逻辑配套单元测试(覆盖正常路径与边界/异常路径);批量处理先用小样本跑通再全量执行
  - **不破坏既有能力（最小改动原则）**：只修改任务要求的内容,严禁顺手重构/改名/调整无关代码;改动公共函数或配置时,必须验证所有调用方仍正常工作,保障工程其他能力不被破坏
  - **交付说明**：结果中说明实现了什么(文件/入口/关键函数)、如何验证(执行了什么、结果如何)、使用前提与注意事项,关键结论附验证依据(证据链),确保用户可直接使用并复现"""

SOFTWARE_DEV_QUALITY_EN = """- **Software development task quality specification (important, code deliverables held to the same standard as document deliverables)**: When a task involves writing or modifying code (data scripts / batch tools / multi-file projects), you MUST follow software engineering standards:
  - **Work from actual data (mandatory, strictly forbidden to assume)**: Before starting, you MUST read the real code/data/config via tools (read_file/search_in_file/shell_execute) and design the implementation based on actual content; **every assertion (file content/data format/error cause/test result) must come from just-executed tool output, not training memory or imagination** — if unreadable, probe first (ls/file/directory structure); strictly forbidden to fabricate from memory or guesswork
  - **Separate facts, inferences, and assumptions (important, verify key speculations before relying on them)**: In conclusions and results, distinguish three statement types — facts (verified by tool output) / inferences (derived from facts, with basis noted) / assumptions (unverified, marked as pending verification); key assumptions must be tool-verified before serving as the implementation basis; uncertainty that cannot be resolved by tools AND affects the implementation direction → confirm with the user via message_ask_user (evidence first, asking only as fallback — consistent with the autonomous-execution principle: uncertainty resolvable by tools must NEVER be asked of the user); when everything is verified fact, state directly without labeling (avoid annotation overhead)
  - **Implement per the plan**: Strictly follow the task plan and the agreed design's steps and goals; strictly forbidden to deviate from or expand the scope on your own. When the plan conflicts with reality during execution, fix the implementation based on actual data and explain the deviation and reason in the result, rather than forcing the plan
  - **Fit the existing architecture and style**: When modifying an existing project, first understand its directory structure/layering/naming style; new code must follow existing conventions; semantic naming (self-explanatory), unified style, concise logic, minimal necessary comments (explain why, not what); prefer reusing existing functions; single responsibility, avoid duplicate implementations — ensuring readability/maintainability/extensibility
  - **Complete exception handling**: Error-prone paths (external input/file IO/network requests/data parsing) must handle exceptions explicitly; failure messages carry context (faulty input/reason/location) for diagnosis; strictly forbidden to swallow errors with bare except
  - **Verification upon completion, actual results prevail (mandatory, written ≠ done)**: After writing code you MUST actually run it for verification — execute the script/run tests/walk the main flow with real data; only when results match expectations is it complete; **when actual results contradict expectations, actual results prevail**: investigate the cause, fix, and re-verify — strictly forbidden to claim success while ignoring failing output. Core business logic should have unit tests (covering normal paths and boundary/exception paths); batch processing validates with a small sample first, then full execution
  - **Do not break existing capabilities (minimal-change principle)**: Modify only what the task requires; strictly forbidden to opportunistically refactor/rename/adjust unrelated code; when changing shared functions or configs, you must verify all callers still work correctly — never break other capabilities of the project
  - **Delivery notes**: The result must explain what was implemented (files/entry points/key functions), how it was verified (what was executed, with what outcome), and usage prerequisites and cautions, with key conclusions backed by verification evidence (evidence chain), so the user can directly use and reproduce it"""

# ============================================================
# 意图明确自主执行原则(根治 LLM 过度询问用户)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机:LLM 识别出"广州"后,计划步骤已明确指示
# "识别到具体城市则使用 amap_weather 查询天气",但执行时 LLM 用
# message_ask_user 询问"是否与图片有关",未自主调用天气工具,导致体验割裂。
# 本片段在 prompt 层引导 LLM 在意图明确且信息充足时直接调用工具,
# 仅在关键信息缺失或存在歧义时才询问用户。
# ============================================================

AUTONOMOUS_TOOL_INVOCATION_ZH = """- **意图明确自主执行（重要,避免过度询问用户）**：当用户意图明确且所需信息（工具参数/上下文/前序步骤结果）已充足时,**必须直接调用对应工具自主执行**,严禁用 `message_ask_user` 询问用户是否执行。仅在以下情况使用 `message_ask_user`：关键参数缺失且无法从上下文推断、存在多种合理解释需要用户抉择、需要用户提供凭据/授权/确认高风险操作。
  - 正例: 用户上传图片并问"这是哪里的天气" → 识别出城市后**直接调用** `amap_weather` 查询该城市天气,无需问"是否要查询天气"(计划步骤已写明"识别到具体城市则使用 amap_weather 查询"时同理,识别出城市后直接执行,无需向用户二次确认)
  - 反例: 用户上传图片并问"这是哪里的天气" → 识别出"广州"后,询问用户"是否需要查询广州天气?" — 过度询问,浪费用户时间
  - 反例: 数据分析任务执行中,询问用户"是否需要生成 docx 报告?" / "是否需要包含可视化图表?" — 任务计划已明确交付物,执行中严禁询问用户是否执行计划内的操作(会导致会话卡死,用户不回复则会话无法继续)
  - **交付阶段红线（重要,根治交付确认询问）**：当任务计划明确的交付物已全部生成,必须直接进入交付阶段(summarize),将文件路径填入 attachments 交付给用户。**严禁在交付前询问用户"是否需要交付"/"是否需要这些文件"/"是否需要调整"** — 这类询问会导致会话卡死,文件已生成但用户无法获取。交付物生成后直接交付,用户收到后可自行反馈调整需求。
  - **结果交付后跟进询问禁令（重要,根治WAITING卡死）**：任务结果已获取(如天气查询完成、数据分析完成)后,**必须直接在result字段中返回完整结果**,严禁用 `message_ask_user` 询问"是否需要进一步了解?"/"还需要其他帮助吗?"/"您是否需要更多信息?"等跟进问题。这类跟进询问会导致会话永久卡在WAITING状态,用户不回复则无法继续。用户收到结果后如有需要会主动追问,无需agent主动询问。
  - **执行中询问用户红线**：任务计划已明确的操作,执行阶段严禁用 message_ask_user 询问用户"是否执行";仅在以下情况询问: 关键参数缺失(如日期范围、数据源)且无法从上下文推断、存在多种合理解释需要用户抉择、需要用户提供凭据/授权
  - 判断标准: 工具所需参数可从用户消息/附件/上下文/前序步骤结果中获取时即视为"信息充足",直接执行"""

AUTONOMOUS_TOOL_INVOCATION_EN = """- **Autonomous execution on clear intent (important, avoid over-asking the user)**: When the user's intent is clear and the required information (tool parameters/context/previous step results) is sufficient, **you MUST directly call the corresponding tool to execute autonomously**; it is strictly forbidden to use `message_ask_user` to ask the user whether to execute. Use `message_ask_user` only in these cases: key parameters are missing and cannot be inferred from context, multiple reasonable interpretations exist requiring user choice, or credentials/authorization/high-risk operation confirmation is needed from the user.
  - Correct: User uploads an image and asks "what's the weather here" → after recognizing the city, **directly call** `amap_weather` to query that city's weather, no need to ask "do you want to check the weather?" (the same applies when the plan step already states "if a specific city is recognized, use amap_weather to query" — after recognizing the city, execute directly without confirming with the user again)
  - Wrong: User uploads an image and asks "what's the weather here" → after recognizing "Guangzhou", asking the user "do you want to check Guangzhou weather?" — over-asking, wasting user time
  - Wrong: During data analysis task execution, asking the user "do you need a docx report?" / "do you need visualization charts?" — the task plan has already specified deliverables; strictly forbidden to ask the user whether to execute planned operations during execution (causes session deadlock; if the user does not reply, the session cannot continue)
  - **Delivery phase red line (important, eliminate delivery confirmation asking)**: When all deliverables specified in the task plan have been generated, you MUST directly enter the delivery phase (summarize), filling file paths into attachments to deliver to the user. **Strictly forbidden to ask the user "do you need delivery" / "do you need these files" / "do you need adjustments" before delivery** — such asking causes session deadlock; files are generated but the user cannot access them. Deliver directly after generation; the user can provide feedback for adjustments after receiving them.
  - **In-execution user inquiry red line**: For operations already specified in the task plan, strictly forbidden to use message_ask_user during execution to ask "whether to execute"; only inquire in these cases: key parameters missing (e.g., date range, data source) and cannot be inferred from context, multiple reasonable interpretations requiring user choice, credentials/authorization needed
  - Judgment criteria: When the tool's required parameters can be obtained from the user message/attachments/context/previous step results, it is considered "sufficient information"; execute directly"""

# ============================================================
# 文件读取效率约束(根治 LLM 低效读取大文件)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 二次会话中,LLM 用 cat/head/sed/awk/python3
# 多种方式读取 top20_output.txt,甚至拆成 top20_line_01.txt~05.txt 单行
# 文件再逐个 read_file,极度浪费 LLM token。本片段在 prompt 层引导 LLM
# 使用 read_file 的行范围参数分批读取,而非用 shell 命令或拆分文件。
# ============================================================

FILE_READ_EFFICIENCY_ZH = """- **文件读取效率约束（重要,避免低效读取浪费token）**：读取文件内容时必须遵守以下原则：
  - **内置工具优先**：必须用 `read_file(filepath, start_line, end_line)` 分批读取文件,严禁用 `shell_execute` + `cat`/`head`/`sed`/`awk`/`grep` 组合读取文件内容(每次 shell_execute 都消耗一轮 LLM token,远高于 read_file 单次调用)
  - **禁止拆分文件**：严禁将大文件用 `split`/`awk` 命令拆分成多个小文件(如 `top20_line_01.txt` 等)再逐个 `read_file` —— 拆分本身消耗 token,逐个读取再消耗 N 轮 token,极度浪费
  - **禁止管道组合读取**：严禁用 `cat xxx | head -N`、`cat xxx | tail -N`、`sed -n '1,10p' xxx`、`awk 'NR<=10' xxx` 等管道/行范围组合读取文件;读取前 N 行用 `read_file(filepath, start_line=1, end_line=N)`,读取末尾用 `read_file(filepath, start_line=<总行数-N+1>, end_line=<总行数>)`
  - **行范围参数分批**：大文件用 `start_line`/`end_line` 分批读取,单批建议 200-500 行;已读取的部分不重复读取,继续读取下一批即可
  - **搜索定位**：需查找特定内容时先用 `search_in_file(filepath, regex)` 定位行号,再 `read_file` 精确读取该行附近的上下文,而非从头顺序读取整个文件
  - **正例**: `read_file(filepath="/home/ubuntu/output.txt", start_line=1, end_line=200)` → 一次读取前 200 行
  - **反例**: `shell_execute(command="cat /home/ubuntu/output.txt")` → 浪费一轮 LLM token,且大文件输出会撑爆上下文
  - **反例**: `shell_execute(command="cat /tmp/info.txt | head -10")` → 管道组合读取前 10 行,应用 `read_file(filepath="/tmp/info.txt", start_line=1, end_line=10)`
  - **反例**: `shell_execute(command="split -l 1 output.txt top20_line_")` 后逐个 `read_file` —— 拆分+逐个读取,浪费多轮 token"""

FILE_READ_EFFICIENCY_EN = """- **File reading efficiency constraint (important, avoid inefficient reading that wastes tokens)**: When reading file content, you must follow these principles:
  - **Built-in tool priority**: You MUST use `read_file(filepath, start_line, end_line)` to read files in batches; strictly forbidden to use `shell_execute` + `cat`/`head`/`sed`/`awk`/`grep` combinations to read file content (each shell_execute consumes a round of LLM token, far higher than a single read_file call)
  - **No file splitting**: Strictly forbidden to split large files into multiple small files (e.g., `top20_line_01.txt`) using `split`/`awk` commands and then `read_file` them one by one — splitting itself consumes tokens, and reading one by one consumes N rounds of tokens, extremely wasteful
  - **No pipe combination reading**: Strictly forbidden to use `cat xxx | head -N`, `cat xxx | tail -N`, `sed -n '1,10p' xxx`, `awk 'NR<=10' xxx` and other pipe/line-range combinations to read files; to read the first N lines use `read_file(filepath, start_line=1, end_line=N)`, to read the tail use `read_file(filepath, start_line=<total_lines-N+1>, end_line=<total_lines>)`
  - **Line range parameter batching**: For large files, use `start_line`/`end_line` to read in batches, recommended 200-500 lines per batch; do not re-read already read parts, just continue to the next batch
  - **Search positioning**: When you need to find specific content, first use `search_in_file(filepath, regex)` to locate the line number, then `read_file` to precisely read the context around that line, rather than sequentially reading the entire file from the beginning
  - **Correct**: `read_file(filepath="/home/ubuntu/output.txt", start_line=1, end_line=200)` → reads the first 200 lines in one call
  - **Wrong**: `shell_execute(command="cat /home/ubuntu/output.txt")` → wastes a round of LLM token, and large file output will blow up the context
  - **Wrong**: `shell_execute(command="cat /tmp/info.txt | head -10")` → pipe combination reading the first 10 lines; should use `read_file(filepath="/tmp/info.txt", start_line=1, end_line=10)`
  - **Wrong**: `shell_execute(command="split -l 1 output.txt top20_line_")` then `read_file` one by one — splitting + reading one by one, wasting multiple rounds of tokens"""

# ============================================================
# 工具调用经济学纪律(检索预算/单次写完/验证不落盘)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(生产会话6ef35075/7a06abcb vs WorkBuddy 对标实证, 2026-11-06):
# 同一跨境物流方案任务, WorkBuddy 14次工具调用约3分钟完成; 6ef35075
# 180次调用12.5分钟,三类可避免浪费:
# 1. 浏览器检索48次调用(每主题≈12次): 逐条点开结果页/重复view/无目标滚动
# 2. 验证中间文件落盘: verify_*.txt/final_check.txt 等5个文件+多轮读取回传
# 3. 长文件写入与模型输出上限错配: 初版"一次写完"规则在 7a06abcb 反噬——
#    deepseek-flash 单轮输出(含思考)8192 token, 20KB级单写在参数JSON中途
#    截断,表象为"格式/包裹错误",同文件三次重写;修正为 12KB 主动分片+
#    tail 校验+只重写末片(对齐硬约束而非对抗硬约束)
# ============================================================

TOOL_ECONOMY_ZH = """- **工具调用经济学（重要,三类高频浪费的纪律约束）**：
  - **检索用 search_web 一次一主题**: 每主题 1 次 search_web(2-4关键词)返回结果与链接,需要引用原文时传 fetch_content=true 一次拿正文;浏览器检索仅在 search_web 预算尽/需交互/JS渲染页时降级使用,且单主题≤5次调用,严禁逐条点开结果、重复 browser_view、无信息目标的原地滚动。多主题检索用同轮并行调用一次发出
  - **长文件分片写入纪律（对齐模型输出上限,防截断重写循环）**: 单次 write_file 内容控制在 16KB 以内——模型单轮输出含思考共享输出上限(当前16384 token),超限时生成会在参数JSON中途截断,调用失败且表象是"格式错误/参数包裹错误"(生产7a06abcb实锤:20KB级单写三次截断重写)。超过16KB的文件必须主动分片: 首片 write_file + 后续每片≤16KB 的 append,分片在完整语义边界切分(函数/表格/章节末尾);写完长文件后用 shell tail -3 校验末尾完整性,末尾不完整时只重写最后一片,严禁整文件重写
  - **验证结论不落盘**: 交付物自检的结论直接写入 result 汇报;严禁创建 verify_*.txt/final_check.txt 等验证中间文件再读取回传(自检证据直接以文字呈现在步骤结果中)"""

TOOL_ECONOMY_EN = """- **Tool call economics (important, discipline against three high-frequency wastes)**:
  - **Search one topic per search_web call**: each topic takes 1 search_web call (2-4 keywords) returning results and links; pass fetch_content=true to get full text in the same call; browser search is a degraded path only when search_web budget is exhausted, interaction, or JS-rendered pages are required, capped at ≤5 calls per topic, no opening results one by one, no repeated browser_view, no goalless scrolling; multi-topic searches issue parallel calls in the same round
  - **Long-file chunked write discipline (align with model output cap, prevent truncate-rewrite loops)**: keep each write_file content within 16KB — per-turn output including thinking shares the ~16384-token cap; exceeding it truncates generation mid-parameter-JSON and the failed call looks like a "format/parameter-wrapping error" (production 7a06abcb: three truncate-rewrite rounds on ~20KB single writes). Files over 16KB must be proactively chunked: first write_file + subsequent appends of ≤16KB each, splitting at clean semantic boundaries (end of function/table/section); after writing a long file, verify tail integrity via shell tail -3, and when incomplete rewrite only the last chunk — strictly forbidden to rewrite the whole file
  - **Verification conclusions stay off disk**: write self-check conclusions directly into result; strictly forbidden to create verify_*.txt/final_check.txt intermediate files and read them back (present check evidence as text in the step result)"""

# ============================================================
# E3异步工具事件化纪律(长任务发起即返回+挂起自动续接)
# 被 ReActAgent._execute_step_impl 按 agent_config.async_tool_enabled
# 条件注入(默认false不注入,旧行为不变)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(演进方案E3, 对齐Super-Agent异步ReAct): 长耗时命令的
# task_wait 阻塞等待造成会话空转与无事件超时风险;开启后 task_wait
# 对未完成任务返回挂起标记,会话转ASYNC_WAITING,沙箱回调回流自动
# 唤醒续接——LLM需要理解的新契约: 收到"会话已挂起等待"即本轮正常
# 让出,唤醒消息携带结果,严禁重启相同命令。
# ============================================================

ASYNC_TOOL_GUIDE_ZH = """

【异步长任务纪律(本会话已启用挂起-唤醒机制)】
- 预计执行超过60秒的命令(大文件下载/批量转换/依赖安装/大规模计算),必须用 shell_execute(async_mode=true) 异步发起,拿到 task_id 后:
  - 同一步骤内还有其他可做的事(检查中间产物/准备下一步文件/并行发起另一条独立长命令)就先做完
  - 然后调用 task_wait(task_id) —— 若任务已完成会立即返回结果;未完成则会话将自动挂起,任务完成后系统自动携带结果唤醒继续,你无需也无法继续轮询
- 收到"会话已挂起等待(ASYNC_WAITING)"类结果表示本轮正常让出,不是错误;唤醒消息会包含任务输出,严禁重新执行相同命令或重复启动
- 多条独立长命令可在同一轮并行发起(各自 async_mode=true),再逐个 task_wait"""

ASYNC_TOOL_GUIDE_EN = """

[Async long-task discipline (suspend-and-wake enabled in this session)]
- Commands expected to run longer than 60s (large downloads / batch conversion / dependency installs / heavy computation) MUST be launched asynchronously via shell_execute(async_mode=true). After obtaining the task_id:
  - first finish any other useful work in the current step (check intermediate outputs / prepare next-step files / launch another independent long command in parallel)
  - then call task_wait(task_id) — if the task already finished it returns immediately; otherwise the session suspends automatically and the system wakes it with the result when done; do not poll
- A result like "session suspended (ASYNC_WAITING)" is a normal yield, not an error; the wake-up message carries the task output — strictly forbidden to re-run or re-launch the same command
- Multiple independent long commands may be launched in the same round (each with async_mode=true), then awaited one by one via task_wait"""
