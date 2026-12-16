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

"""附件处理提示词片段：扩展名映射、图片决策树、并行去重与技能优先级。"""

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""共享提示词片段(DRY 优化)

将多处重复的提示词内容提取为共享常量,被 system.py / planner.py / react.py
共同引用。修改时只需改一处,避免同步遗漏导致多 prompt 间漂移。

设计原则:
- 片段是无状态字符串,不含 .format 占位符(避免与各 prompt 的占位符冲突)
- 片段内容应聚焦"数据型规则"(如扩展名→工具映射、自检清单条目),
  而非"行为型约束"(行为约束允许在各 prompt 中以不同上下文强化)

EN片段说明:
- 中文母版位于 prompts/zh/(system.py, planner.py, react.py),英文包位于 prompts/en/
- ZH/EN 片段成对维护,由 test_prompt_pack_parity.py 保证数量、占位符与纯度一致
- 提示词包按工作语言选择,见 prompts/packs.py 的 get_prompt_pack
"""
# ============================================================
# 附件处理决策树(8 种扩展名映射 + 附件技能优先原则)
# 被 PLANNER_SYSTEM_PROMPT / REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
# ============================================================

ATTACHMENT_EXTENSION_MAP_ZH = """- **扩展名识别策略**：根据附件扩展名选择读取方式：
  - 文本类（.txt/.md/.csv/.json/.log/.py/.js/.xml/.yaml/.html 等）：用 read_file 直接读取
  - Excel（.xlsx/.xls）：用 openpyxl 或 pandas 读取
  - Word（.docx）：用 python-docx 读取
  - PDF（.pdf）：用 pdfplumber 或 pypdf 读取
  - PowerPoint（.pptx）：用 python-pptx 读取
  - 图片（.png/.jpg/.jpeg/.gif/.bmp/.webp）：步骤仅描述"识别图片内容（OCR/物体/位置/场景描述）"的目标,识别手段由执行阶段按自身能力决策——执行模型支持视觉时图片已直发可直接看图分析(严禁用任何工具重新获取已附带图片的内容);仅当执行模型不支持视觉(图片未随消息附带)时才降级到视觉理解 MCP 工具（如有配置）;Pillow 仅用于读取元数据（EXIF/GPS/尺寸）;**严禁 browser_navigate 访问本地图片**（浏览器禁止访问本地文件路径，详见 <browser_rules>）
  - 压缩包（.zip/.tar/.tar.gz/.gz）：用 unzip 或 tar 命令解压后读取内部文件
  - 未知格式：先用 shell_execute 执行 `file` 命令检测文件类型，再选择对应工具"""

ATTACHMENT_EXTENSION_MAP_EN = """- **Extension recognition strategy**: Select the reading method based on the attachment extension:
  - Text (.txt/.md/.csv/.json/.log/.py/.js/.xml/.yaml/.html, etc.): Use read_file directly
  - Excel (.xlsx/.xls): Use openpyxl or pandas
  - Word (.docx): Use python-docx
  - PDF (.pdf): Use pdfplumber or pypdf
  - PowerPoint (.pptx): Use python-pptx
  - Image (.png/.jpg/.jpeg/.gif/.bmp/.webp): Describe only the GOAL of "recognizing image content (OCR/object/location/scene description)" in the step; the execution phase decides the means by its own capability — when the executor model supports vision, images are attached inline and can be analyzed directly (strictly forbidden to re-obtain the content of already-attached images via any tool); degrade to a visual understanding MCP tool (if configured) ONLY when the executor model lacks vision (images not attached inline); Pillow is only for reading metadata (EXIF/GPS/size); **strictly forbidden to use browser_navigate to access local images** (browser tools cannot access local file paths, see <browser_rules>)
  - Archive (.zip/.tar/.tar.gz/.gz): Use unzip or tar command to extract, then read internal files
  - Unknown format: First use shell_execute to run the `file` command to detect the file type, then select the corresponding tool"""

# ============================================================
# 图片附件识别决策树(根治 LLM 误用 browser_navigate 访问本地图片;
# 并根治已直发图片的二次获取弯路——生产73a51f42实锤: 步骤内图片按
# 设计驱逐后,LLM 绕道 browser_navigate(OSS URL)→空白→自建本地HTML
# +HTTP服务→browser_view 重看已附带图片,浪费10+次工具调用)
# 被 REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
# ============================================================

IMAGE_ATTACHMENT_DECISION_TREE_ZH = """- **图片附件识别决策树（重要,按优先级从高到低选择,严禁跳过低级工具后再回退）**：
  1. **最高优先级:图片已附带时直接看图**：上下文出现"[图片已附带]"标记表示图片已附在本步骤首轮消息中,直接对图进行视觉理解/OCR/物体识别/位置推断/场景描述,严禁再用任何工具(视觉理解MCP工具/browser_navigate/browser_view/构建本地HTML页面)重新获取同一图片内容——首轮看图结论是可靠直接证据,后续凭记忆继续执行
  2. **沙箱本地图片文件用 view_image 查看**：需要查看沙箱内生成/渲染的图片(文档渲染页/图表/截图/分割结果/3D渲染帧等)时,调用 `view_image(filepath=...)` 将图片注入视觉上下文后直接查看;**严禁自建HTML页面+HTTP服务+browser_view绕道查看本地图片**
  3. **图片未附带时(执行模型不支持视觉),首选视觉理解 MCP 工具(如有配置)**：用于视觉理解/OCR/物体识别/位置推断/场景描述。此类工具仅支持 http(s) URL，直接使用附件清单中该附件 "(OSS: <URL>)" 标注的地址作为 image_source 传入
  4. **次选 shell_execute + Pillow**：仅用于读取图片元数据（EXIF/GPS/尺寸/拍摄时间），不用于视觉理解;**EXIF时间与画面矛盾时以画面为准**——EXIF DateTime反映文件保存/截图时刻而非拍摄光照(如时间为深夜但画面是白天),场景结论以画面实际内容为准,并可注明"EXIF时间与画面不符(可能为截图/转发图)"
  5. **严禁 browser_navigate 访问本地图片**：浏览器工具禁止访问 `file:///` 协议，违反会触发工具错误并浪费 token;同样**严禁用浏览器查看已附带图片(含其OSS URL)**——浏览器直开纯图片URL时页面状态为空,自建HTML包装重看属冗余调用
  6. **严禁将附件上传到第三方图床/网盘换取URL（数据泄露红线）**：附件的网络地址已在附件清单 "(OSS: ...)" 中提供，禁止把用户文件上传到任何外部服务"""

IMAGE_ATTACHMENT_DECISION_TREE_EN = """- **Image attachment recognition decision tree (important, select by priority from high to low, strictly forbidden to skip lower-level tools and then fall back)**:
  1. **Highest priority: view the image directly when attached**: The "[Images attached]" marker in the context means the images are attached inline in this step's first-round message; perform visual understanding/OCR/object recognition/location inference/scene description directly; strictly forbidden to re-obtain the same image content via ANY tool (visual understanding MCP tool/browser_navigate/browser_view/building a local HTML page) — first-round visual conclusions are reliable direct evidence; continue from memory in later rounds
  2. **View sandbox-local image files via view_image**: When you need to inspect images generated/rendered inside the sandbox (document render pages/charts/screenshots/segmentation results/3D render frames, etc.), call `view_image(filepath=...)` to inject the image into the visual context and view it directly; **strictly forbidden to build a local HTML page + HTTP server + browser_view detour to view local images** (production 799d80fc: the detour wasted 8+ tool calls)
  3. **When images are NOT attached (executor model lacks vision), prefer visual understanding MCP tool (if configured)**: For visual understanding/OCR/object recognition/location inference/scene description. Such tools only accept http(s) URLs; pass the "(OSS: <URL>)" address annotated in the attachment list as image_source
  4. **Fallback shell_execute + Pillow**: Only for reading image metadata (EXIF/GPS/size/shooting time), not for visual understanding; **when EXIF time contradicts the picture, the picture prevails** — EXIF DateTime reflects the file save/screenshot moment rather than the shooting lighting (e.g., time is midnight but the scene is daytime); scene conclusions follow the actual picture content, optionally noting "EXIF time inconsistent with picture (likely a screenshot/forwarded image)"
  5. **Strictly forbidden browser_navigate to access local images**: Browser tools cannot access `file:///` protocol; violation triggers tool errors and wastes tokens; likewise **strictly forbidden to view already-attached images (including their OSS URLs) via browser** — opening a raw image URL in the browser yields an empty page; wrapping it in a self-built HTML page to re-view it is a redundant call
  6. **Strictly forbidden uploading attachments to third-party image hosts/file services for URLs (data leak red line)**: The network address of attachments is already provided in the attachment list "(OSS: ...)"; never upload user files to any external service"""

# ============================================================
# 并行工具调用语义去重约束(防止同一目标并行调用语义重复工具)
# 被 REACT_SYSTEM_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
# ============================================================

PARALLEL_TOOL_DEDUP_ZH = """- **并行工具调用语义去重（重要,避免同一目标多工具冗余）**：并行 tool_calls 应针对独立目标,严禁同一目标并行调用语义重复工具
  - 反例：同一图片同时调用 `browser_navigate(file:///...)` + `shell_execute(PIL Image.open)` + 视觉理解 MCP 工具 —— 三者目标均为"识别图片内容",应择优选用,失败再降级
  - 正例 1：并行调用 视觉理解 MCP 工具 + `shell_execute(ls -la /home/ubuntu/upload/)` —— 一个识别图片,一个确认文件存在,目标独立
  - 正例 2：并行调用 `mcp_amap_weather(city="广州")` + `mcp_amap_weather(city="深圳")` —— 同一工具不同参数,查询不同城市,目标独立"""

PARALLEL_TOOL_DEDUP_EN = """- **Parallel tool call semantic deduplication (important, avoid multi-tool redundancy for the same target)**: Parallel tool_calls should target independent goals; it is strictly forbidden to call semantically duplicate tools in parallel for the same target
  - Negative example: For the same image, calling `browser_navigate(file:///...)` + `shell_execute(PIL Image.open)` + visual understanding MCP tool in parallel — all three aim to "recognize image content"; you should prefer the best tool and fall back only on failure
  - Positive example 1: Parallel call visual understanding MCP tool + `shell_execute(ls -la /home/ubuntu/upload/)` — one recognizes the image, one confirms file existence, independent goals
  - Positive example 2: Parallel call `mcp_amap_weather(city="Guangzhou")` + `mcp_amap_weather(city="Shenzhen")` — same tool with different params, querying different cities, independent goals"""

# 附件技能优先原则(单独提取,因 PLANNER 与 REACT/EXECUTION 上下文措辞略有差异,
# 但核心约束完全相同,提取为常量保证一致性)
ATTACHMENT_SKILL_PRIORITY_ZH = """- **附件技能优先**：若系统已注入相关附件技能提示（如 pdf技能/excel技能/docx技能，可通过上下文中的 `[附件技能提示: xxx]` 标记识别），必须优先按指南操作，禁止绕过技能自行实现"""

ATTACHMENT_SKILL_PRIORITY_EN = """- **Attachment skill priority**: If the system has injected relevant attachment skill hints (e.g., pdf skill/excel skill/docx skill, identifiable by the `[附件技能提示: xxx]` marker in the context), you must prioritize following the guide and must not bypass the skill to implement on your own"""
