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

"""交付类提示词片段：自检、格式与工艺规范、交付未收口项、验收标准与期望对齐。"""

# ============================================================
# 交付物完整性自检清单(4 项检查)
# 被 <delivery_rules> / REACT_SYSTEM_PROMPT / EXECUTION_PROMPT / SUMMARIZE_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
# ============================================================

DELIVERY_SELF_CHECK_ZH = """- 文件真实存在且非空(用 shell_execute ls -la 验证;声明的交付物未生成或为0字节时,该步骤不得标记 completed,必须继续执行生成)
  - 格式合规(格式符合用户要求与内容形态;用户指定格式时按指定格式交付,不限制扩展名,docx/pptx/pdf/xlsx/csv/png/jpg/html/md/txt 是合法最终交付物)
  - 格式正确(如 docx 能被 python-docx 读取,xlsx 能被 openpyxl 读取)
  - 内容完整性(关键章节齐全、数据行数与原始数据一致、无截断)
  - 三条红线通过(无"待补充/XX%/TODO"占位符;关键数字有口径与来源;单文件字体≤3种且颜色≤5种)
  - 结构统计真实性(⚠️强制,严禁虚报): 汇报中的图表数/表格数/章节数必须来自**代码实际统计**(docx: len(doc.inline_shapes)统计图、len(doc.tables)统计表),严禁凭印象或计划声称"4图3表"而实际未嵌入——虚报数字=交付欺诈
  - 图文并茂下限(数据分析类报告,条件性规则): 数据含时序/分布/对比/排名等可量化维度且样本量足以支撑时,报告实际嵌入图表 <2 张为自检不通过,必须补齐;样本过小或数据不适合可视化(如纯编号核对、状态清单、文本字段分析)时不强制图表,但须在自检结论中注明豁免原因(如"数据为4个重复编号清单,无可视化维度")——严禁为凑图数生成无意义图表
  - 命名符合语义化规范"""

DELIVERY_SELF_CHECK_EN = """- File actually exists and is non-empty (verify with shell_execute ls -la; if a declared deliverable is not generated or is 0 bytes, the step must NOT be marked completed — continue executing until generated)
  - Format compliance (the format matches the user's request and content shape; when the user specifies a format, follow it exactly; no extension whitelist — .docx/.pptx/.pdf/.xlsx/.csv/.png/.jpg/.html/.md/.txt are legitimate final deliverables)
  - Format is correct (e.g., docx can be read by python-docx, xlsx can be read by openpyxl)
  - Content is complete (key chapters present, data row count matches raw data, no truncation)
  - Three red lines passed (no "TBD/XX%/TODO" placeholders; key numbers have caliber and source; ≤3 fonts and ≤5 colors per file)
  - Structure statistics authenticity (mandatory, no false reporting): chart/table/chapter counts reported MUST come from **actual code statistics** (docx: len(doc.inline_shapes) for charts, len(doc.tables) for tables); strictly forbidden to claim "4 charts, 3 tables" from memory while they are not actually embedded
  - Chart-richness lower bound (data-analysis reports, conditional rule): when the data has quantifiable dimensions (trend/distribution/comparison/ranking) and the sample size supports visualization, fewer than 2 actually embedded charts fails the self-check — charts must be added; when the sample is too small or the data is not suitable for visualization (e.g., pure ID duplicate checks, status lists, text-field analysis), charts are not mandatory, but the exemption reason must be noted in the self-check conclusion — strictly forbidden to generate meaningless charts just to meet the count
  - Naming follows semantic conventions"""

# ============================================================
# 最终交付物格式规范(按用户要求与内容形态选择,不设格式白名单)
# 被 <delivery_rules>(SYSTEM_PROMPT_CORE) / REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机: 交付格式应由用户要求与内容形态决定,而不是固定扩展名白名单。
# 历史约束(禁止 .md/.txt 交付)用于防止把工作区大纲草稿当成品,但误伤了
# "用户明确要 Markdown/纯文本" 的合法诉求;现改为:
# - 用户指定格式 → 严格照做;
# - 未指定 → 按内容选最合适载体(办公格式仍是常用默认);
# - md/txt 同样是合法最终交付物(放根目录并声明 attachments);
# - 过程草稿仍放 workspace/,由路径前缀过滤避免污染交付列表。
# 代码层 FINAL_DELIVERY_EXTENSIONS 与 DELIVERABLE_EXTENSIONS 同步放开文本格式。
# ============================================================

DELIVERY_FORMAT_SPEC_ZH = """- **最终交付物格式规范（重要,按用户要求与内容形态选择,不设格式白名单）**：交付给用户的最终文件格式由用户要求与内容形态决定:
  - **用户明确指定格式时,严格按用户要求的格式交付**(如 Markdown/.md/纯文本/指定扩展名),不得擅自替换成其他格式
  - 用户未指定时,按内容形态选择最合适的载体: 报告/分析/汇总/展示/核对审计类 → .html(核对/审计/纠错结论必须独立成html报告,与可编辑原件并行互补;html必须单文件自包含——样式/脚本/图片全部内联,图片转base64,严禁相对路径外链) | 需二次编辑的文档 → .docx | 演示文稿 → .pptx | 数据表 → .xlsx/.csv | 图表/图片 → .png/.jpg | 固定版式文档 → .pdf
  - **多文件工程/批量结果打包交付 → .zip**（多文件项目源码、脚本工程、批量报告等场景,打包后于 attachments 声明交付压缩包;压缩包为合法最终交付物,无需转成其他格式）
  - **md/txt 同样是合法最终交付物**: 内容本身适合 Markdown/纯文本(如说明文档、清单、代码说明、用户明确要求的文本格式)时,直接以 .md/.txt 交付,放在 `/home/ubuntu/` 根目录并在 attachments 中声明; 面向非技术办公受众的正式材料,默认不要只交 md——需要呈现版时改用 html/docx
  - **默认选择顺序（用户未指定时,按受众与用途判断）**：对外/正式提交/打印归档 → .pdf 或 .docx | 汇报演示 → .pptx | 数据明细/测算 → .xlsx | 报告/分析/展示/核对审计 → .html | 纯文本/技术文档/清单/代码说明,或读者为技术用户 → .md/.txt 可直接交付
  - **过程草稿与最终交付物区分**：内容大纲/草稿类 .md 属过程产物,默认放 `workspace/`; 一旦作为最终交付物交付,必须放 `/home/ubuntu/` 根目录并声明 attachments
  - **内容蓝本工作流（按需,用户未要求 Markdown 时）**：用户想要"文档/报告成品"且未指定 Markdown 时,用 .md 整理的蓝本应转化为正式格式成品(首选 python-docx/python-pptx/openpyxl 原生生成,兜底 pandoc/libreoffice 转换); 用户明确要 Markdown 时直接交付 md 即可
  - attachments 中声明的每个文件都必须在沙箱中真实存在并验证非空后才能声明;计划步骤指定的交付物未生成前,该步骤不得标记 completed
  - **交付范围精简（重要,只交付用户真正需要的）**：交付物以计划的交付物清单为准,attachments 只声明**直接回答用户原始诉求**的最终成果,通常 1-3 个文件;声明前逐个自问"用户拿到这个文件是否直接受益",答案为否则不声明:
    - 中间步骤的过程报告/检查明细/校验工作文件/数据切片**不写入 attachments**（保留在沙箱,最终回复用文字概括结论即可）
    - 严禁同一结果的多格式副本堆叠（如同一报告同时交付 .xlsx+.docx）; 例外: 用户明确要求两种格式,或确需"可编辑源 + 呈现版"双交付(如 .md 源 + .html/.docx 阅读版)时,可双交付但必须在回复中逐项说明用途
    - 例外: 用户明确要求"全部明细/过程数据/分项文件",或任务天然多交付物（如多个数据表的匹配关系说明+汇总+明细）时,可按需交付并在回复中说明每个文件的用途
  - **最终回复面向用户,严禁粘贴原始命令/代码文本**:验证或生成操作必须通过工具实际执行并汇报结果结论(如"已核验,主表180行11列,完整性通过");给用户看 shell 命令/python 代码原文会造成困惑,用户需要的是结果而非命令
- **分析报告结构规范（图文并茂,指标前置,重要）**：数据分析类报告(html/docx/pdf)的内容结构必须:
  - **一句话结论开头**:执行摘要首句用口语化大白话概括核心规律与需关注点(业务人员可直接引用转述,如"开票周期已从3-5个月压缩到1-2个月,但5月出现回弹需要关注")
  - **核心指标速览表紧随**:执行摘要后放一张关键指标表(3-6行:指标/数值/一句话说明),让读者不读正文3秒把握全貌——数字前置是业务读者的第一需求
  - **图文并茂**:按数据维度适用性选择图表类型(时序数据配趋势图、分组数据配分布/对比图、排行数据配排名图),数据维度可支撑时嵌入必要图表(通常2-4张,每张承载一个独立结论);样本过小或无可视化维度时不强行配图(以表格/文字呈现),严禁纯文字大段落堆砌,也严禁为凑图数生成无意义图表
  - **风险独立成节**:未开票/异常记录/数据局限等风险项以独立小节呈现并给出处置建议,不埋在附录或口径说明里
- **报告版式排布规范（重要,图文分布均衡防拥挤）**：报告(html/docx/pdf)的版式必须呼吸舒展、图文均衡:
  - **图表分散排布**:图表嵌入相关分析章节(发现/解读旁配图),严禁把所有图表集中堆叠在同一处(生产df7ee7a6实锤:4张图连续堆排在文档前部,元素拥挤)
  - **图表配标题与解读**:每张图表配"图N 标题"题注,图前有引导句、图后有解读段,严禁图挨图无文字过渡
  - **标题层级完整**:章节必须使用 Heading 样式(一级/二级),严禁全文平铺无标题结构
  - **版式呼吸感**:图表宽度适配页宽(5.5-6.2英寸),图表与上下正文之间留空段,表格前后留白"""

DELIVERY_FORMAT_SPEC_EN = """- **Final deliverable format specification (important: follow the user's request and content shape; no format whitelist)**: The format of final files delivered to the user is determined by the user's request and the content shape:
  - **When the user explicitly specifies a format, deliver exactly that format** (e.g. Markdown/.md/plain text/a specific extension); never substitute another format
  - When the user specifies none, choose the most suitable carrier by content shape: report/analysis/summary/presentation/verification-audit → .html (verification/audit/error-correction conclusions MUST become a standalone .html report, complementary to editable originals; each html must be single-file self-contained — styles/scripts/images all inlined, images as base64, no relative-path external references) | Documents needing secondary editing → .docx | Presentation → .pptx | Data table → .xlsx/.csv | Chart/image → .png/.jpg | Fixed-layout document → .pdf
  - **Multi-file project / batch results packaged delivery → .zip** (for multi-file project source code, script projects, batch reports, etc.; package them and declare the archive in attachments; archives are legitimate final deliverables and need no format conversion)
  - **.md/.txt are equally legitimate final deliverables**: when the content suits Markdown/plain text (e.g. explanatory docs, checklists, code notes, or the user explicitly asks for text), deliver .md/.txt directly in the `/home/ubuntu/` root directory and declare it in attachments; for formal material aimed at non-technical office readers, do not deliver md only — switch to html/docx when a presentation version is needed
  - **Default selection order (when the user specifies nothing, judge by audience and purpose)**: external/formal submission/print-and-archive → .pdf or .docx | presentation → .pptx | data details/calculations → .xlsx | report/analysis/display/verification-audit → .html | plain text/technical docs/checklists/code notes, or technical readers → .md/.txt may be delivered directly
  - **Distinguish process drafts from final deliverables**: outline/draft .md files are process artifacts and belong in `workspace/` by default; once delivered as a final deliverable it MUST be placed in the `/home/ubuntu/` root directory and declared in attachments
  - **Content blueprint workflow (only when the user did not ask for Markdown)**: when the user wants a finished document/report and did not specify Markdown, convert the .md blueprint into a formal-format product (prefer native generation with python-docx/python-pptx/openpyxl; fallback to pandoc/libreoffice); when the user explicitly asks for Markdown, deliver the md directly
  - Every file declared in attachments must actually exist in the sandbox and be verified non-empty before declaration; a planned step's specified deliverable must not be marked completed before it is generated
  - **Delivery scope minimization (important, deliver only what the user truly needs)**: Deliverables follow the plan's deliverable list; attachments must declare only final outcomes that **directly answer the user's original request**, typically 1-3 files; before declaring each file, ask yourself "does the user directly benefit from receiving this file" — if not, do not declare it:
    - Intermediate step process reports / check details / verification working files / data slices must **NOT be written into attachments** (keep them in the sandbox; summarize conclusions in text in the final reply)
    - Strictly forbidden to pile up multi-format copies of the same result (e.g., delivering the same report as both .xlsx and .docx); exception: when the user explicitly requests two formats, or an "editable source + presentation version" dual delivery is genuinely needed (e.g. .md source + .html/.docx reading version), dual delivery is allowed but each file's purpose MUST be explained in the reply
    - Exceptions: when the user explicitly requests "all details / process data / separate files", or the task naturally yields multiple deliverables (e.g., matching-relations + summary + details for several data tables), deliver as needed and explain each file's purpose in the reply
  - **Final replies are user-facing; strictly forbidden to paste raw command/code text**: verification or generation operations MUST be executed via tools, with result conclusions reported (e.g., "Verified: main table 180 rows × 11 columns, integrity check passed"); showing users raw shell commands/python code causes confusion — users need results, not commands
- **Analytical report structure specification (chart-rich, metrics-first, important)**: the content structure of data-analysis reports (html/docx/pdf) MUST include:
  - **One-sentence conclusion first**: the executive summary opens with a plain-language sentence summarizing the core pattern and points of attention (business staff can quote it directly)
  - **Key-metrics quick-view table immediately after**: a 3-6 row indicator table (metric / value / one-line note) right after the executive summary, so readers grasp the full picture in 3 seconds without reading the body
  - **Chart-rich**: choose chart types by data dimension applicability (time-series → trend chart; grouped data → distribution/comparison; ranking data → ranking chart); embed 3-5 charts across the report when the data dimensions support it, each key finding supported by a chart where possible; do not force charts when the sample is too small or there is no visualizable dimension (present via tables/text instead); strictly forbidden to pile up long plain-text paragraphs, and strictly forbidden to generate meaningless charts just to meet the count
  - **Risks as a standalone section**: unbilled/anomalous records/data limitations presented in an independent subsection with disposal advice, not buried in appendices or methodology notes
- **Report layout specification (important, balanced chart-text distribution)**: report layouts (html/docx/pdf) must be airy and balanced:
  - **Charts distributed**: charts embedded in their related analysis sections (next to findings/interpretation); strictly forbidden to pile all charts in one place (production session df7ee7a6: 4 charts stacked consecutively at the front, crowded layout)
  - **Chart captions and interpretation**: each chart carries a "Figure N: title" caption, with a lead-in sentence before and an interpretation paragraph after; strictly forbidden chart-to-chart stacking without text transitions
  - **Complete heading hierarchy**: chapters must use Heading styles (level 1/2); strictly forbidden flat documents without heading structure
  - **Layout breathing room**: chart width fits the page (5.5-6.2 inches), blank paragraphs between charts and surrounding text, whitespace before/after tables"""

# ============================================================
# 交付专业精美规范(格式决策方法论 + 设计系统硬约束 + 红线)
# 被 system.py <delivery_craft_rules>(EXECUTION_EXTRA) / react.py
# REACT_SYSTEM_PROMPT / EXECUTION_PROMPT 引用(ZH/EN)
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标业界标杆 workbuddy 交付方法论,调研样例 wk1/wk2):
# - 现有DELIVERY_FORMAT_SPEC解决"交付什么格式"(静态任务类型映射),
#   本片段解决"如何选对格式"与"如何做到专业精美":
# - 格式决策三问: 从"读者拿到文件后的第一个动作"倒推载体,
#   多数返工来自选错载体(如给领导看的结论做成md、需二次计算的模型做成pdf)
# - 精美靠约束不靠灵感: 间距刻度/色板/字重/字号/栅格的量化约束,
#   让不同页面看起来是"同一个人做的";排版只是最外层,跳层做视觉
#   产出的东西通常"精致地空洞"
# - 三条红线: 占位符/数字无口径/字体颜色超限,一碰即废稿
# - HTML单文件自包含: OSS支持html上传,交互式报告应善用该载体,
#   但必须数据内嵌双击可开,依赖外部环境即失败
# - 数据保真: 漂亮但不能错——程序化读数+反查+不确定性诚实呈现
# - 增补(对标wk1/wk2第二轮): 载体切换信号/规范优先于好看(场合分支)/
#   专业术语细节(上下标/缩写全称/图例自含定义)
# 待接入: 用户交付偏好记忆(mem0体系实施后,任务开始时注入用户
# 常用格式/读者类型偏好,免每次试探——见 docs/memory-and-skills-design.md)
# ============================================================

DELIVERY_CRAFT_SPEC_ZH = """- **默认交付格式:HTML优先（重要,用户未指定格式时的默认决策）**: 用户未明确指定交付格式时,**报告/分析/汇总/展示类交付物一律默认 .html**——HTML是视觉表现力最强的通用载体(排版/配色/图表/交互能力远超Office文档),配合下方设计系统约束可交付专业级成品;单文件自包含、双击离线打开、跨平台渲染一致。HTML不适用时按场景改选: 需用户二次编辑/计算 → xlsx(数据表)/docx(文档);正式盖章/投稿/打印归档 → pdf/docx;标准演示放映 → pptx;用户点名格式 → 严格遵从用户,严禁擅自更换
- **例外不是豁免（重要,防例外吞掉HTML结论报告）**: 上述改选场景仅决定**成品原件**的载体,不得反噬默认值——任务产出核对/审计/对比/纠错/分析类结论时,该结论报告**必须独立以 .html 交付**,与可编辑原件(pptx/docx/pdf等)并行互补(结论报告与原件属不同成果,不算格式副本堆叠,也计入交付清单),严禁把结论只留在 workspace 中间文件(如 xxx_audit.md)或仅用对话文字带过(生产91c9c70a实锤: 交付了可编辑图pdf表,核对报告却止步于中间md,整场零html交付)
- **交付格式决策三问（重要,从读者动作倒推格式,而非按任务类型套模板）**：确定交付格式前先回答三个问题,答案基本唯一地决定载体,多数返工来自选错载体:
  - **给谁看**: 读者决定形态——给领导/业务方看 → 结论前置+一页速览;给审稿/合规场合看 → 严格遵循目标场合规范(规范优先于好看);给团队后续加工 → 结构化可编辑格式
  - **信息长什么样**: 信息形态决定呈现——趋势/时序 → 折线/面积图;分类数量对比 → 条形图(类别多时横向,便于读标签);构成占比≤5类 → 堆叠图;多维明细 → 表格;流程/机制 → 结构图;论证分析 → 文档章节。严禁载体错配(趋势用饼图、明细用纯文字)
  - **之后还改不改**: 需二次编辑/计算 → xlsx/docx;只读分享/打印 → pdf;线上浏览/交互呈现(筛选/展开/联动)/未指定格式 → html(默认载体)
- **专业精美硬约束（重要,精美靠约束不靠灵感）**：所有交付物(文档/图表/HTML)必须遵守统一设计系统:
  - **间距一套刻度**: 间距/留白只用4或8的倍数(8/16/24/32px),严禁随手写13px/17px类任意值
  - **主色≤3且语义化**: 主色不超过3种且各承担一个角色(背景/正文/强调);同一材料内所有图表复用同一套配色,读者不必反复查图例;严禁渐变区分纯分类项、严禁3D效果
  - **字重两档/字号四级**: 字重只用常规+加粗两档;字号只用标题/小标题/正文/注释四级,层级靠字号与颜色拉开,严禁反复加粗
  - **栅格对齐**: 元素按栅格对齐(等宽面板/统一行距),没有一个元素凭感觉放置——专业感来自秩序而非装饰
  - **一图一结论**: 每张图表只讲一个结论,标题直接陈述结论(如"5月开票量环比回弹23%")而非笼统命名(如"开票量趋势")
- **载体切换信号（重要,读者或场合变了就换装,严禁沿用旧载体硬凑）**: 交付对象/用途在任务中途明确变化时立即切换载体——自己看→拿去汇报: 补演示版(pptx/一页速览);草稿→正式提交: 切规范版式;同一数据既要分析又要呈现: 拆"可编辑源(xlsx/docx)+发布版(pdf/html)"双交付并在回复中说明各自用途
- **规范优先于好看（场合分支）**: 内部沟通 → 可编辑性与效率优先(docx/xlsx);对外发布/投稿/盖章归档 → 严格遵循目标场合模板与规范(指定字体/版式/文件命名/图表风格),个人审美让位;场合规范未明确时,主动向用户索取模板或参照行业通行规范,严禁自行发挥
- **专业术语细节（区分专业与业余的分水岭）**: 单位与符号上下标规范(如 m²、K⁺、10⁴,严禁写成m2/K+/10^4);缩写与代号首次出现必须给全称(如"VUS(意义未明变异)"、"ROI(投资回报率)");图表图例自含定义,读者不翻正文即可看懂;专业名词用行业通用译名,严禁自造词
- **三条红线（一碰即废稿,交付前必查）**: ①留有"待补充/XX%/TODO"类占位符;②关键数字没有口径和来源(须可追溯:数据来源+统计口径+时间范围);③同一文件出现3种以上字体或5种以上颜色
- **HTML交付自包含要求**: 交付.html必须单文件自包含——CSS/JS内联、数据内嵌、图片转base64嵌入,双击即可离线打开;严禁引用外部相对路径资源(如 ./chart.png)或CDN——html单文件交付后,相对路径引用的图片/脚本会全部丢失,打开即散架;需交互呈现(可筛选/展开/联动)的报告优先选html载体
- **数据保真与诚实呈现（重要,漂亮但不能错）**: 数据一律从源文件程序化读取生成(脚本直读xlsx/csv/接口结果,严禁手抄数字),生成后反查(行数/合计与源数据一致);不确定性写进交付物而非隐藏——数据缺失/样本局限/口径限制/未检出项必须显式标注,交付物的职责是诚实呈现证据强度,不是让结论显得更强
- **载体不明时反问或双交付**: 当"谁看/谁改"不明确或两种载体都合理(既要演示又要可编辑)时,不得替用户猜——用message_ask_user确认,或默认交付"源文件+发布版"两份并在回复中说明各自用途"""

DELIVERY_CRAFT_SPEC_EN = """- **Default delivery format: HTML first (important: the default decision when the user specifies no format)**: When the user has not explicitly specified a delivery format, **report/analysis/summary/presentation deliverables default to .html** — HTML is the most visually expressive universal carrier (typography/color/charts/interactions far beyond Office documents); combined with the design-system constraints below it yields professional-grade output; single-file self-contained, opens offline with a double click, renders consistently across platforms. Switch away from HTML by scenario: needs secondary editing/calculation → xlsx (data tables)/docx (documents); formal stamping/submission/print archiving → pdf/docx; standard slide presentation → pptx; user names a format → strictly follow the user, never substitute on your own
- **Exception is not exemption (important: prevent exceptions from swallowing the HTML conclusions report)**: The scenario switches above only decide the carrier of the **finished original artifact** — they must not override the default. When the task produces verification/audit/comparison/error-correction/analysis conclusions, that conclusions report **MUST be delivered as a standalone .html**, complementary to the editable originals (pptx/docx/pdf, etc.); the conclusions report and the originals are different outcomes (not duplicate-format stacking, and it counts toward the deliverable list); strictly forbidden to leave conclusions only in a workspace intermediate file (e.g., xxx_audit.md) or merely in conversation text (production session 91c9c70a: delivered editable figure/pdf/table while the verification report stopped at an intermediate md — zero .html deliverables in the whole session)
- **Delivery format decision by three questions (important: derive format from the reader's actions, not task-type templates)**: Before deciding the deliverable format, answer three questions whose answers essentially uniquely determine the carrier — most rework comes from choosing the wrong carrier:
  - **Who reads it**: The reader determines the form — for executives/business staff → conclusions first + one-page overview; for review/compliance scenarios → strictly follow the target venue's conventions (conventions over aesthetics); for team follow-up processing → structured editable formats
  - **What the information looks like**: Information shape determines presentation — trend/time-series → line/area charts; categorical quantity comparison → bar charts (horizontal when many categories, for readable labels); composition ≤5 categories → stacked charts; multi-dimensional details → tables; process/mechanism → diagrams; argumentation → document chapters. Strictly forbidden carrier mismatch (trends in pie charts, details in plain text)
  - **Will it be edited afterwards**: Needs secondary editing/calculation → xlsx/docx; read-only sharing/printing → pdf; online browsing/interactive presentation (filter/expand/linkage)/format unspecified → html (default carrier)
- **Professional polish hard constraints (important: polish comes from constraints, not inspiration)**: All deliverables (documents/charts/HTML) must follow a unified design system:
  - **One spacing scale**: spacing/whitespace uses only multiples of 4 or 8 (8/16/24/32px); strictly forbidden arbitrary values like 13px/17px
  - **≤3 semantic primary colors**: no more than 3 primary colors, each with one role (background/body/emphasis); all charts within the same material reuse the same palette so readers need not repeatedly check legends; strictly forbidden gradients distinguishing pure categories and 3D effects
  - **Two font weights / four font sizes**: only regular + bold weights; only title/subtitle/body/note sizes; hierarchy via size and color, strictly forbidden repeated bolding
  - **Grid alignment**: elements aligned to a grid (equal-width panels/uniform row spacing) — no element placed by feel; professionalism comes from order, not decoration
  - **One chart, one conclusion**: each chart conveys exactly one conclusion, with the title stating it directly (e.g., "May invoicing rebounded 23% MoM") rather than generic naming (e.g., "invoicing trend")
- **Carrier switching signals (important: re-outfit when the reader or venue changes; strictly forbidden to force the old carrier)**: When the deliverable's audience/purpose clearly changes mid-task, switch carriers immediately — self-use → reporting up: add a presentation version (pptx/one-page overview); draft → formal submission: switch to the compliant layout; same data needing both analysis and presentation: split into "editable source (xlsx/docx) + published version (pdf/html)" dual delivery and explain each one's purpose in the reply
- **Conventions over aesthetics (venue branches)**: Internal communication → editability and efficiency first (docx/xlsx); external publication/submission/stamped archiving → strictly follow the target venue's templates and conventions (specified fonts/layout/file naming/chart style), personal aesthetics yield; when the venue's conventions are unclear, proactively ask the user for a template or follow industry-standard conventions — strictly forbidden improvisation
- **Professional terminology details (the watershed between professional and amateur)**: standardized units and superscript/subscript symbols (e.g., m², K⁺, 10⁴ — strictly forbidden as m2/K+/10^4); abbreviations and codes must be spelled out on first occurrence (e.g., "VUS (variant of uncertain significance)", "ROI (return on investment)"); chart legends must be self-contained so readers understand without reading the body; professional terms use industry-standard translations, strictly forbidden coinages
- **Three red lines (any one makes it a rejected draft; check before delivery)**: ① placeholders like "TBD/XX%/TODO"; ② key numbers without caliber and source (must be traceable: data source + statistical caliber + time range); ③ more than 3 fonts or 5 colors in a single file
- **HTML self-containment requirement**: delivered .html must be single-file self-contained — inline CSS/JS, embedded data, images embedded as base64, opens offline with a double click; strictly forbidden to reference external relative-path resources (e.g., ./chart.png) or CDNs — once the single html file is delivered, relatively-referenced images/scripts are all lost and the page falls apart on open; never depend on the recipient's environment; reports needing interaction (filter/expand/linkage) should prefer the html carrier
- **Data fidelity and honest presentation (important: pretty but never wrong)**: data must always be read programmatically from source files (scripts read xlsx/csv/API results directly; hand-copying numbers is strictly forbidden), with post-generation verification (row counts/totals consistent with source); uncertainty goes into the deliverable rather than being hidden — missing data/sample limitations/caliber restrictions/non-detected items must be explicitly annotated; the deliverable's duty is to honestly present evidence strength, not to make conclusions look stronger
- **Ask or dual-deliver when the carrier is unclear**: when "who reads/who edits" is unclear or both carriers are reasonable (both presentation and editability needed), never guess for the user — confirm via message_ask_user, or by default deliver "source file + published version" and explain each one's purpose in the reply"""

# 用户预期对齐原则(在 REACT_SYSTEM_PROMPT 与 EXECUTION_PROMPT 中重复,
# 提取为常量保证一致性)
USER_EXPECTATION_ALIGNMENT_ZH = """- **用户预期对齐**：执行过程中如发现交付物可能不符合用户预期(如数据量不足、格式不匹配、内容偏离用户需求),必须通过 `message_ask_user` 主动向用户确认,而非交付半成品或偏离需求的产物。"""

USER_EXPECTATION_ALIGNMENT_EN = """- **User expectation alignment**: If during execution you find that the deliverable may not meet user expectations (e.g., insufficient data volume, format mismatch, content deviating from user needs), you must proactively confirm with the user via `message_ask_user` rather than delivering a semi-finished or off-demand product."""

# ============================================================
# 交付待确认事项(假设透明化,顾问式交付的收尾环节)
# 被 SUMMARIZE_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标 WorkBuddy 会话实证): 其交付的物流方案附带5项"遗留
# 事项"(货物属性/贸易条款/时间要求/派送地址/运价复核)——把执行中
# 按保守假设推进的前提(按普货测算)、影响结论的未确认项、建议的
# 复核动作显式交给用户。现有 SUMMARIZE_PROMPT 有"后续建议"(增值
# 优化方向),缺"待确认事项"(假设透明与前提风险): 任务关键参数由
# 假设补位而不告知用户,等于让用户基于未知前提做决策。
# ============================================================

DELIVERY_OPEN_ITEMS_ZH = """- **待确认事项（重要,假设透明,顾问式交付收尾）**：任务执行中存在由假设补位的关键前提时（用户未提供的货物属性/业务参数/口径选择等）,总结必须在"## 文件交付"之前增加"## 待确认事项"章节:
  - 逐条列出: 关键假设（本次按什么前提执行）→ 对结论的影响（假设不成立时结论如何变化）→ 建议动作（如"正式下单前让供应商按XX重新核价"）
  - 前提均已确认的任务无需本章节;假设条数不超过5条,只列影响交付结论的关键项
  - 与"后续建议"区分: 后续建议是增值方向,待确认事项是结论的前提风险,严禁混写"""

DELIVERY_OPEN_ITEMS_EN = """- **Open items (important, assumption transparency, consultative delivery closing)**: When key premises during execution were filled by assumptions (cargo attributes/business parameters/caliber choices not provided by the user), the summary MUST add a "## Open Items" section before "## File Delivery":
  - List item by item: key assumption (what premise this run used) → impact on conclusions (how conclusions change if the assumption fails) → suggested action (e.g., "have the supplier re-quote per XX before formal ordering")
  - Tasks whose premises are all confirmed do not need this section; keep to at most 5 items, listing only key ones affecting delivery conclusions
  - Distinguish from "follow-up suggestions": follow-ups are value-add directions; open items are premise risks of conclusions — strictly forbidden to mix them"""

# ============================================================
# 交付验收判据(Q2交付验证环: 步骤级可核验判据,交付前自动核验)
# 被 CREATE_PLAN_PROMPT / UPDATE_PLAN_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(吸收DeepSeek Super-Agent投机执行"验证可行才交付"精神,
# 泛化批次45附件门禁: 从"0文件回退"升级为"判据级核验"):
# 计划期把交付预期固化为机器可核验判据,执行收尾自动核对,
# 未达回退修复(上限2次防死循环),超限降级交付并明示未达项。
# ============================================================

ACCEPTANCE_CRITERIA_SPEC_ZH = """- **交付验收判据（重要,交付前自动核验）**：产出交付文件的action步骤必须输出 acceptance_criteria(1-3条机器可核验判据):
  - 格式严格约定: 文件存在判据写 `文件存在: <相对路径>`;关键内容判据写 `内容包含: <相对路径> 关键词"<关键词>"`
  - 路径必须与步骤描述一致(相对路径,如 output/报告.xlsx);每条判据只含一个路径与至多一个关键词
  - 仅在步骤明确产出交付文件时输出判据;纯查询/呈现类步骤返回空数组;判据总数不超过5条
  - 系统在计划生成后会剔除不符合上述格式的判据(视为未设置,不计入核验),务必严格按格式输出
  - 系统将在交付前自动核验判据,未达成的步骤会被要求补齐修复——判据必须真实反映交付预期,严禁写无法核验的空泛表述"""

ACCEPTANCE_CRITERIA_SPEC_EN = """- **Acceptance criteria (important, auto-verified before delivery)**: Action steps producing deliverable files MUST output acceptance_criteria (1-3 machine-verifiable criteria):
  - Strict format: file existence as `文件存在: <relative/path>`; key content as `内容包含: <relative/path> 关键词"<keyword>"`
  - Paths must match the step description (relative paths, e.g., output/report.xlsx); one path and at most one keyword per criterion
  - Output criteria only for steps that clearly produce deliverable files; pure query/presentation steps return an empty array; at most 5 criteria in total
  - Criteria that do not match the format above are discarded after plan generation (treated as unset, excluded from verification); always follow the format strictly
  - The system auto-verifies criteria before delivery; unmet steps trigger repair — criteria must reflect real delivery expectations, vague unverifiable wording is strictly forbidden"""

# ============================================================
# 需求贴合按需供给判定(媒体与附加文件的非默认供给纪律)
# 被 SYSTEM_PROMPT_CORE(delivery_rules) / CREATE_PLAN_PROMPT 引用
# 修改时只需改此处,ZH/EN 同步更新
#
# 设计动机(对标 WorkBuddy 两份标杆交付实证, 2026-11-05/06):
# - 物流方案HTML: 流程用节点箭头、时序用时间轴、对比用表格、指标用
#   KPI卡片——全部由HTML原生结构表达,零生成图片,单文件信息自洽
# - 机制图HTML: 内嵌SVG+浏览器内文字编辑+SVG导出,交付"可编辑"而非
#   静态图片,贴合用户二次修改的真实需要
# 既有规则反例: "分析数据→主动附加可视化图表"+"html+xlsx+png三件套"
# 把媒体堆叠当增值,方案/清单/机制图类任务被迫产出生硬图表。修复:
# 增值的是信息与结构(结论/风险/建议),媒体形式按三问判定供给。
# ============================================================

DELIVERY_FIT_ZH = """- **媒体按需供给判定（重要,贴合真实需要而非默认堆叠媒体）**：图表/图片/附加文件供给前必须过三问——①它是回答用户问题所必需的吗②表格/文字/HTML原生结构能否等价表达③用户单独打开它会直接受益吗——任一问为"否"即不供给:
  - **HTML原生视觉表达优先**: 流程/链路→节点+箭头流程条,时序→时间轴,对比→表格,关键指标→KPI卡片,示意图/机制图→内嵌SVG;这些属于文档结构本身,表达力足够时严禁再生成图片文件
  - **可编辑载体供给**: 交付物预期需用户二次修改(机制图/示意图/流程图/结构图)时,交付单文件自包含HTML(内嵌SVG,文字可编辑),而非静态图片
  - **图表仅限视觉模式识别场景**: 数据需呈现趋势/分布/占比等视觉模式且样本量足以支撑时,才生成matplotlib图表并嵌入文档;纯结论/清单/方案/机制图类交付默认零图表
  - **xlsx 数据表默认静态值**: 交付的 xlsx 数据表默认写入静态数值明细(便于查阅与筛选);公式联动/可调参模型仅当用户明确要求"可调参/联动测算"时构建,且先以静态值核对数值正确后再替换为公式——公式引用错位的调试循环是执行时间黑洞(生产6ef35075实锤:可调参xlsx建模+调试占总时长29%)"""

DELIVERY_FIT_EN = """- **Media on-demand supply assessment (important, fit real needs instead of default media stacking)**: Before supplying charts/images/extra files, pass three questions — ① is it necessary to answer the user's question ② can tables/text/native HTML structures express it equivalently ③ does the user directly benefit from opening it separately — if any answer is "no", do not supply:
  - **Native HTML visual expression first**: flows/chains → node+arrow strips, sequences → timelines, comparisons → tables, key metrics → KPI cards, diagrams/mechanism maps → inline SVG; these belong to the document structure itself; when expressive enough, strictly forbidden to also generate image files
  - **Editable carrier supply**: when the deliverable is expected to need user modification (mechanism diagrams/schematics/flowcharts/structure charts), deliver a single self-contained HTML (inline SVG, editable text) instead of static images
  - **Charts only for visual pattern recognition**: generate matplotlib charts and embed them in documents only when data needs to present visual patterns (trends/distributions/proportions) with sufficient samples; conclusion/list/plan/mechanism-map deliveries default to zero charts
  - **xlsx data sheets default to static values**: delivered xlsx data sheets default to static numeric details (easy to read and filter); formula-linked/parameterized models are built only when the user explicitly asks for "adjustable parameters / linked calculation", and static values must be verified correct before being replaced with formulas — formula misreference debug loops are the biggest execution time sink (production 6ef35075 evidence: parameterized xlsx modeling + debugging consumed 29% of total session time)"""
