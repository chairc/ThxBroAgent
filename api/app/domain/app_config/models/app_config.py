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

"""运行时配置领域模型。

定义 LLM 运行时 DTO（模型目录经 `to_llm_config()` 转换而来）与
Agent/MCP/A2A/文件展示等配置结构、枚举与派生规则。
"""
import uuid
from enum import Enum
from typing import Dict, Optional, List, Any, Union

from pydantic import BaseModel, HttpUrl, Field, ConfigDict, model_validator, field_validator
from typing_extensions import Literal

from app.domain.ports.sandbox.contract import SANDBOX_WORKSPACE_DIR


class ThinkingMode(str, Enum):
    """DeepSeek V4思考模式枚举

    ENABLED: 开启思考模式，模型先推理后回答，响应携带reasoning_content
    DISABLED: 关闭思考模式，模型直接回答，无推理过程
    OFF: 完全不注入extra_body.thinking参数(第三方/视觉模型网关兼容)。
         qwen-vl-max/gpt-4o等非DeepSeek系网关可能拒绝未知body参数返回400,
         指向此类网关时(视觉兜底模型)应配置off而非disabled
    """
    ENABLED = "enabled"
    DISABLED = "disabled"
    OFF = "off"


class LLMProvider(str, Enum):
    """LLM服务提供商枚举

    OPENAI: OpenAI兼容协议，涵盖 DeepSeek/GLM/Qwen/Kimi 等主流国产模型
    ANTHROPIC: Anthropic Messages协议
    GEMINI: Google Gemini协议
    """
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"


# 多模态模型名注册表(supports_image_input=auto时按模型名推断):
# 覆盖主流视觉模型系列,匹配规则为模型名小写后的子串匹配。
# 显式配置true/false时永远优先于auto推断;新模型可随时补充此表或显式配置。
_MULTIMODAL_MODEL_PATTERNS: List[str] = [
    "gpt-4o", "gpt-4.1", "gpt-4-turbo", "chatgpt-4o",  # OpenAI视觉系
    "o3", "o4-mini",                                     # OpenAI推理系(视觉输入)
    "qwen-vl", "qwen2-vl", "qwen2.5-vl", "qwen3-vl", "qvq",  # Qwen视觉系
    "glm-4v", "glm-4.5v", "glm-5",                       # GLM视觉系
    "gemini", "claude", "grok-4",                        # 海外多模态系
    # DeepSeek视觉系: vl为开源系; deepseek-flash为新一代原生视觉模型
    # (官方图像理解指南, 承接已下线的v4-flash-vision-exp请求);
    # 注意v4系纯文本模型(deepseek-v4-flash/pro)不含"deepseek-flash"子串,不会误命中
    "deepseek-vl", "deepseek-flash", "deepseek-v4-flash-vision",
    "doubao-vision", "step-1v", "minicpm-v",             # 国产视觉系
    "llava", "pixtral", "internvl", "gemma-3",           # 开源视觉系
]


def infer_image_support(model_name: str) -> bool:
    """按模型名推断是否支持图像输入(多模态)

    保守策略: 仅匹配注册表中的明确视觉模型系列,未命中一律视为纯文本,
    避免误开导致API返回400(会话a34fcdc1教训: deepseek-v4-flash非多模态)。

    Args:
        model_name: 模型名称
    """
    lowered = (model_name or "").lower()
    return any(pattern in lowered for pattern in _MULTIMODAL_MODEL_PATTERNS)


# 思考不可关闭模型注册表(子串匹配): 命中的模型 thinking.type 仅支持 enabled,
# 显式配置disabled或强制轮关闭思考都会被网关400拒绝。
# GLM-5.3-Flash/FlashX官方文档: "thinking.type 仅支持 enabled,不支持关闭思考"。
_THINKING_EXCLUSIVE_MODEL_PATTERNS: List[str] = [
    "glm-5.3-flash",  # 命中 glm-5.3-flash 与 glm-5.3-flashx(子串包含)
]


def infer_thinking_always_on(model_name: str) -> bool:
    """按模型名推断思考模式是否不可关闭(始终思考模型)

    命中注册表的模型思考开关只支持enabled: OpenAILLM构造期据此自愈
    disabled配置为等效enabled,强制工具调用轮也不再关闭思考,
    防止网关400导致会话中断(与infer_image_support同模式的保守推断)。

    Args:
        model_name: 模型名称
    """
    lowered = (model_name or "").lower()
    return any(pattern in lowered for pattern in _THINKING_EXCLUSIVE_MODEL_PATTERNS)


class LLMConfig(BaseModel):
    """LLM提供商配置

    模型与思考模式的推荐组合：
    - deepseek-v4-pro + thinking_mode=ENABLED: 深度推理场景（默认）
    - deepseek-v4-flash + thinking_mode=DISABLED: 快速响应场景
    也可自由组合，如v4-pro关闭思考或v4-flash开启思考
    """
    provider: LLMProvider = LLMProvider.OPENAI  # LLM服务提供商，OpenAI兼容协议涵盖 DeepSeek/GLM/Qwen/Kimi
    base_url: HttpUrl = "https://api.deepseek.com"
    api_key: str = ""
    model_name: str = "deepseek-v4-pro"
    temperature: float = Field(0.7)
    max_tokens: int = Field(8192, ge=0)
    thinking_mode: ThinkingMode = ThinkingMode.ENABLED  # 思考模式开关，对应extra_body.thinking.type
    reasoning_effort: str = Field("high", pattern=r"^(low|medium|high|max|xhigh)$")  # 思考强度，仅thinking=enabled时生效
    context_window: int = Field(64000, gt=0)  # 模型上下文窗口大小(token)，用于TokenCounter判定压缩阈值
    # LLM调用最大重试次数(批次50,503容错增强): 503/502服务不可用时自动重试
    # 默认5次,配合指数退避(503/502最长30s),给服务端充分恢复时间
    max_retries: int = Field(default=5, ge=1, le=10)
    # 单次LLM调用读超时(秒): 流式响应中相邻数据块的最大等待,超时抛ReadTimeout进入重试。
    # 流式生成期间delta持续到达不会触发,仅拦截"连接挂死无任何字节"的异常连接
    # (会话da330dae根因: 调用首字节前挂死,原3600s硬编码需等1小时,任务被300s看门狗误杀)
    timeout_seconds: int = Field(default=300, ge=30, le=3600)
    # 是否支持图像输入(多模态): 控制截图/用户图片是否以image_url块发送给LLM。
    # 三态配置,原值持久化(前端可配,解析延迟到LLM构造时):
    # - "auto"(默认,推荐): 按model_name查_MULTIMODAL_MODEL_PATTERNS注册表推断,
    #   切换模型时零维护自动适配;未命中注册表一律视为纯文本(保守策略)
    # - true: 显式声明视觉模型(注册表未收录的新模型用),恒为最终决定权
    # - false: 显式声明纯文本模型(deepseek-v4-flash/pro等),含image_url时API返回400
    #   (会话a34fcdc1根因: deepseek-v4-flash非多模态,browser_view截图构建image_url被拒;
    #    注意deepseek-flash为新一代原生视觉模型,已收录注册表,勿混淆)
    supports_image_input: Union[bool, Literal["auto"]] = "auto"
    # 并发限流: 单进程内LLM最大并发调用数(信号量),0=不限制。
    # 值需对齐LLM套餐RPM额度: 套餐500RPM→max_concurrency=100(留余量给重试)。
    # 8 worker × 100 = 800 并发,接近500RPM上限时tenacity自动退避重试。
    # 每个LLM实例独立信号量(planner/react各自限流),同模型实例间不共享。
    max_concurrency: int = Field(default=0, ge=0)
    # 厂商差异请求头(如第三方网关的鉴权/路由头),空时不注入
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    # 厂商差异请求体参数(作为extra_body合并),空时不注入
    extra_body: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("api_key", mode="before")
    @classmethod
    def _coerce_none_api_key(cls, value):
        """YAML空值容错: api_key: 会解析为None,统一归一化为空串

        api_key可由环境变量在运行期注入;若文件值为None直接参与模型校验会
        导致整个AppConfig加载失败(前端"读取应用配置失败"),故先归一化。
        """
        return "" if value is None else value

    @field_validator("thinking_mode", mode="before")
    @classmethod
    def _coerce_yaml_bool_thinking_mode(cls, value):
        """YAML 1.1布尔字面量容错: PyYAML将裸off/on解析为False/True

        thinking_mode: off 是自然写法,但会被PyYAML解析成布尔而非字符串,
        此处归一化回枚举语义(False→OFF, True→ENABLED),避免配置加载失败。
        """
        if value is False:
            return ThinkingMode.OFF
        if value is True:
            return ThinkingMode.ENABLED
        return value

    @property
    def resolved_image_support(self) -> bool:
        """解析最终的多模态能力布尔值(auto→按注册表推断,显式值原样返回)

        原值(supports_image_input)保持三态持久化,前端GET可区分auto/显式;
        本属性是唯一的解析出口,消费方(LLM构造等)一律读此属性。
        """
        if self.supports_image_input == "auto":
            return infer_image_support(self.model_name)
        return bool(self.supports_image_input)

    @property
    def resolved_thinking_always_on(self) -> bool:
        """解析模型是否为思考不可关闭(始终思考)模型

        与supports_image_input不同,本能力由模型决定而非用户偏好,
        无三态配置: 直接按model_name查注册表推断,GLM-5.3-Flash系
        显式配disabled会400,由OpenAILLM构造期自愈为等效enabled。
        """
        return infer_thinking_always_on(self.model_name)


def derive_vision_fallback_config(main_config: LLMConfig) -> LLMConfig:
    """主LLM具备图像能力时,自动派生轻量化视觉兜底配置(模型目录未单独配置视觉模型时)

    视觉点击(visual_click)的截图理解需要低温度/短输出的专注参数,故复用主配置的
    模型与凭据,仅特化生成参数,消除"主LLM多模态但视觉配置缺失→视觉点击降级不可用"。

    Args:
        main_config: 主配置
    """
    derived = main_config.model_copy(deep=True)
    derived.thinking_mode = ThinkingMode.OFF
    derived.reasoning_effort = "low"
    derived.temperature = 0.2
    derived.max_tokens = 1024
    derived.supports_image_input = "auto"  # 主模型已具备图像能力,随模型名推断
    return derived


class AgentConfig(BaseModel):
    """Agent通用配置"""
    max_iterations: int = Field(default=100, gt=0, lt=1000)  # Agent最大迭代次数
    max_retries: int = Field(default=3, gt=1, lt=10)  # 最大重试次数
    max_search_results: int = Field(default=10, gt=1, lt=30)  # 最大搜索结果条数
    # 会话级超时熔断: 超过阈值时注入提示引导LLM快速收敛,0表示不启用
    # 单位:秒。生产配置14400(4小时),warning 12000(200分钟,83%阈值);此处default为安全兜底
    # max_iterations 需与超时联动: 生产 max_iterations=300, 平均每次迭代30-60s, 约覆盖4小时
    session_timeout_seconds: int = Field(default=1800, ge=0, le=14400)
    session_warning_seconds: int = Field(default=1500, ge=0, le=14400)
    # 专业能力关键词(外置): 用于ReAct识别需优先MCP工具的步骤
    # 默认覆盖多模态能力与通用专业领域服务,运维可通过config.yaml调整
    special_capability_keywords: List[str] = Field(default_factory=lambda: [
        # 多模态能力
        "图片", "图像", "多模态", "ocr", "语音", "视频", "视觉",
        "image", "vision", "speech", "video",
        # 专业领域服务(通用能力类别,非特定供应商,通常由MCP工具提供)
        "天气", "weather", "地图", "map", "位置", "location",
        "翻译", "translate", "汇率", "exchange",
    ])
    # 流式输出开关: 启用后最终答案切片流式推送,降低用户感知时延
    # 默认True(开启)。关闭时保持一次性返回完整MessageEvent(is_final=True)
    stream_final_answer: bool = True
    # 流式切片配置
    stream_chunk_min_chars: int = Field(default=50, ge=10, le=500)  # 单片最小字符数(避免过细)
    stream_chunk_max_chars: int = Field(default=300, ge=50, le=2000)  # 单片最大字符数(避免过粗)
    stream_chunk_delay_ms: int = Field(default=30, ge=0, le=500)  # 切片推送间隔(毫秒,模拟流式节奏)
    # 思考过程流式开关(改进A): 启用后将 reasoning_content 切片流式推送到「思考中」区域
    # 复用上述 stream_chunk_* 切片配置。默认True(开启)。
    # 关闭时后端不推送思考事件(reasoning_content 仍写 memory,行为同现状),紧急回滚设False
    stream_thinking: bool = True
    # 对话提炼为技能的模式(管理端-通用配置可改):
    # - "auto"(默认): 轻量LLM判定本轮回答值得沉淀后自动下发提示事件,同时保留手动入口
    # - "manual": 不做自动判定,仅保留回答下方的手动"存为技能"入口
    # - "off": 关闭提炼,既不自动提示,前端也不展示手动入口
    skill_extraction_mode: Literal["off", "auto", "manual"] = "auto"
    # Shell 命令输出流式开关(改进B): 启用后命令执行期间轮询 read_shell_output 增量推送 console
    # 中间事件 is_streaming=True 仅推 SSE,CALLED 携带完整 console 确保回放完整。默认True(开启)。
    # 关闭时 CALLED 一次性返回增量 console(行为同现状),紧急回滚设False
    stream_shell_output: bool = True
    # 工具按需装配开关: 启用后基于步骤描述关键词过滤工具,降低单轮token消耗
    # 默认False(关闭),保持向后兼容。启用时按需过滤,过滤后工具数<min_tools时回退全量装配
    tool_filter_enabled: bool = False
    tool_filter_min_tools: int = Field(default=3, ge=1, le=20)  # 过滤后最小工具数,低于此值回退全量
    # Batch 39 / 方向2: 工具调用预算外置配置
    # 运维可通过 config.yaml 覆盖默认预算(search_web=8/deep_research=2/browser_navigate=10)
    # 空字典(默认)使用 budget_tracker._DEFAULT_BUDGETS;非空字典覆盖对应工具的预算
    # 示例: {"search_web": 10, "deep_research": 3} 仅覆盖这两项,其余保持默认
    tool_budgets: Dict[str, int] = Field(default_factory=dict)
    # C3检索语义化: LLM轻量重排开关(planner降级档LLM, 失败自动降级原序;
    # 关闭时检索行为与既有完全一致, 紧急回滚设False)
    retrieval_rerank_enabled: bool = True
    # C3查询扩展: 管理员追加同义词组(组名→同义词列表, 与retrieval内置词典合并,
    # 同名覆盖), 供领域词包扩展(如船舶/舰船/船只)
    query_expansion_groups: Dict[str, List[str]] = Field(default_factory=dict)
    # Q2交付验证环: 计划验收判据核验开关(SUMMARIZING前对照文件清单逐条核对,
    # 未达回退修复上限2次;旧计划无判据时零行为变化,紧急回滚设False)
    delivery_verification_enabled: bool = True
    # Q2交付验证环严格模式: False(默认)=无法判定的判据只在交付摘要可见、不阻断交付
    # (存量已落库计划兼容);True=无法判定与未达成同等对待,触发修复回退(回滚开关)
    delivery_verification_strict_unverifiable: bool = False
    # Q1进展监督(Watchdog): 规则层(步骤重复/工具空转/连续失败)+fast档语义复核;
    # observe=只告警(默认,零行为影响), enforce=命中注入一次性修正提示
    watchdog_enabled: bool = True
    watchdog_intervention_mode: str = "observe"  # observe(只告警) / enforce(注入修正提示)
    # E3异步工具事件化: task_wait对未完成的后台任务改为"会话挂起+完成回流自动唤醒"
    # (消除串行阻塞等待与长任务无事件超时风险)。默认false保持既有阻塞等待语义,
    # 灰度路径: false(旧行为) → true小流量 → 默认(对齐方案四步放量)
    async_tool_enabled: bool = False
    # Q3工具审批与审计留痕: 按工具效果分级(read/write/dangerous)治理
    # - "off"(默认): 门禁不构建,零行为变化
    # - "observe": write/dangerous照常执行,旁路审计留痕(灰度观测期)
    # - "enforce": dangerous首次调用拦截,引导LLM经message_ask_user征求用户
    #   批准,批准后同参数重试放行(审计表共享状态,多副本安全);write仅审计
    tool_approval_mode: Literal["off", "observe", "enforce"] = "off"
    # Q3 enforce灰度: 按会话稳定哈希分桶,仅命中比例的会话进入enforce,
    # 其余会话降级observe(同一会话跨invoke桶位稳定,不会忽拦忽放);
    # 0=全量observe(回滚开关), 100=全量enforce
    tool_approval_enforce_ratio: int = Field(default=0, ge=0, le=100)
    # Q3 enforce工具白名单: 非空时仅列出的工具进入拦截,其余仍旁路审计;
    # 空=所有dangerous工具进入拦截(用于按工具逐个放量)
    tool_approval_enforce_tools: List[str] = Field(default_factory=list)
    # Q3分域记忆: shared=用户域共享(默认,兼容存量), isolated=Bot角色域;
    # isolated时按(bot_id,user_id)分片,冷启动检索回退shared兜底
    memory_scope: Literal["shared", "isolated"] = "shared"
    # 当前部署的Bot身份(分域键); memory_scope=isolated时必填
    bot_id: str = ""
    # Q3工具效果分级外置覆盖(函数名→read/write/dangerous,非法值忽略走内置映射);
    # 用于MCP业务工具等未收录名称的按业务定级
    tool_effect_overrides: Dict[str, str] = Field(default_factory=dict)
    # S1 Coordinator-Worker会话分层: 每主会话本地Worker并发上限。
    # 默认0=关闭(delegate_workers工具不注册,回到单会话串行形态,零行为变化);
    # >0时ReAct工具列表注入delegate_workers(派生会话并发执行无依赖子任务)
    worker_max_concurrency: int = Field(default=0, ge=0, le=10)
    # S1: 单个Worker执行超时(秒),超时停止Worker会话并按失败聚合
    worker_timeout_seconds: int = Field(default=900, ge=60, le=7200)
    # S1子预算切分: 全部Worker合计最多占父会话剩余工具额度的比例,
    # 每个Worker按份额/并发数均分;其余留给Coordinator整合与重试
    worker_budget_share_ratio: float = Field(default=0.6, gt=0, le=1)

    @field_validator("tool_approval_mode", "skill_extraction_mode", mode="before")
    @classmethod
    def _coerce_yaml_bool_literal(cls, value):
        """YAML1.1布尔防御: 裸off/on会被解析器读成False/True(E2E实测:
        config中tool_approval_mode: off导致整配置加载失败),此处规范化
        False→"off";其余非法值仍交由Literal校验拒绝。"""
        if value is False:
            return "off"
        return value
    # AX轮安全护栏: 沙箱技能脚本同步白名单——仅白名单内技能的scripts/目录同步进
    # 云沙箱。office四件套为项目内置已审计技能; computer-operator为第三方未审计
    # 脚本,默认不进沙箱(其SKILL.md护栏已限定仅本地桌面端使用,本白名单为第二道
    # 硬闸)。运维纪律: 新增带脚本的系统技能须经人工审计后加入本白名单。
    sandbox_skill_scripts_allowlist: List[str] = Field(default_factory=lambda: [
        "pdf", "docx", "pptx", "xlsx",
    ])


class FilePresentationConfig(BaseModel):
    """文件展示策略配置(外置 + 集中化)

    将原本硬编码在SessionService._is_likely_process_file中的过程文件识别模式
    外置到配置,运维可根据业务场景调整,无需改代码重新部署。

    交付质量校验: 将原本分散在MemoryConfig的excluded_extensions/max_deliverable_files
    集中到本配置,实现交付物过滤规则单一数据源,避免双套规则不一致。
    """
    # 文件类型交付优先级(数值越大越靠前)
    file_type_priority: Dict[str, int] = Field(default_factory=lambda: {
        ".xlsx": 100, ".xls": 100, ".csv": 95,
        ".docx": 90, ".doc": 90,
        ".pdf": 85, ".pptx": 85, ".ppt": 85,
        ".png": 80, ".jpg": 80, ".jpeg": 80, ".gif": 75,
        ".md": 70,
        ".html": 65, ".htm": 65,  # HTML交付物(用户明确要求web页面/HTML时为合法交付物)
        ".txt": 60,
        ".json": 50,
        ".py": 30, ".js": 30, ".sh": 30,
        ".log": 20,
    })
    default_file_priority: int = 40  # 未知扩展名默认优先级

    # 过程文件识别模式(满足任一即视为过程文件,从交付列表中剔除)
    log_extensions: List[str] = Field(default_factory=lambda: [".log"])  # 日志类必定为过程文件
    # 中间产物扩展名(必定过滤不看文件名): AI生成的非交付物中间文件
    # 默认空列表: HTML等扩展名不再一刀切过滤,改由 intermediate_path_prefixes(路径前缀)
    # 独占中间产物拦截职责——/tmp/和/workspace/下的HTML分片由路径过滤,根目录HTML为合法交付物
    # 历史: 批次51曾将.html/.htm加入此列表(会话b6505eb7网页抓取产物误交付),
    # 但会话b30b3e14暴露该一刀切策略误杀用户明确要求的HTML交付物(用户"输出html给我"却收不到)
    intermediate_extensions: List[str] = Field(default_factory=lambda: [])
    # 中间产物路径前缀(批次51,必定过滤): 这些路径下的文件视为过程文件
    # 设计意图: /home/ubuntu/workspace/和/tmp/设计用于存放中间产物,根目录存放最终交付物
    # 最可靠信号: 即使AI未遵守提示词将中间产物放对目录,路径仍是强过滤信号
    intermediate_path_prefixes: List[str] = Field(default_factory=lambda: [
        f"{SANDBOX_WORKSPACE_DIR}/",
        "/tmp/",
    ])
    script_extensions: List[str] = Field(default_factory=lambda: [".py", ".js"])  # 脚本类过程文件扩展名
    script_name_patterns: List[str] = Field(default_factory=lambda: [
        "analysis", "analyze", "report", "generate", "gen",
        "create", "process", "build", "summary",
        # 批次51新增: 覆盖网页抓取/数据处理/校验类工具脚本(会话b6505eb7暴露)
        "extract", "append", "inspect", "verify",
        "fetch", "scrape", "parse", "convert",
        "scan", "download",
    ])  # 脚本类过程文件名匹配模式(子串匹配,大小写不敏感)
    text_process_extension: str = ".txt"  # 文本过程文件扩展名
    text_process_name_patterns: List[str] = Field(default_factory=lambda: [
        "_check", "check_", "_preview", "preview_",
        "_syntax", "syntax_", "_cols", "cols_",
        "_debug", "debug_", "_temp", "temp_",
        "_test", "test_", "_overview", "overview_",
        "section", "_v1", "_v2", "_v3", "_v4", "_v5",
        "data_check", "column_overview", "final_check",
        "syntax_check", "cols_check", "date_check",
        "data_preview", "analysis_output", "analysis_section",
        "extra_clean", "clean_report", "report_data",
        # 扩展过程文件模式(覆盖数据分析场景常见过程文件)
        # 注意: 仅使用精确模式,避免误杀final_result.txt等正常交付物
        # 通用性设计: 默认值仅含通用过程文件模式,业务特定模式(如v4_basic/final_cols)
        # 由业务方在config.yaml中按需声明,确保通用型框架不绑定具体业务
        "_summary", "summary_", "data_summary",
        "analysis_result", "data_analysis",
        "_out", "out_", "_md5", "md5_",
        "_short",
        # 切片文件模式(覆盖 read_file 行切片 + sed -n 'N,Mp' 输出常见命名)
        # 设计动机: LLM 用 read_file 读取大文件后,可能用 write_file 创建
        # lines91_95.txt / lines_91_95.txt 等切片文件暂存内容,误写入 attachments
        # 子串匹配"lines"会覆盖该模式,极少数用户交付物命名为 headlines/timelines
        # 时会被误杀,但通常真正交付物应使用语义化命名(report/summary等)
        "lines",
        # 批次51新增: 覆盖网页抓取/文本提取中间产物(会话b6505eb7暴露)
        # extracted: forrester_extracted.txt/gartner_extracted.txt/ai_trends_extracted.txt
        # headings: headings.txt(标题提取中间产物)
        # fetched/scraped/parsed: 抓取/爬取/解析的文本中间产物
        "extracted", "headings", "raw_", "_raw",
        "fetched", "scraped", "parsed", "content_",
    ])  # 文本过程文件名匹配模式(子串匹配,大小写不敏感)

    # 交付物过滤集中化配置(原MemoryConfig字段迁移至此,单一数据源)
    # 临时文件扩展名: 命中即从交付列表剔除(不看文件名,仅看扩展名)
    # 与log_extensions区别: log_extensions仅过滤.log(过程文件识别),excluded_extensions覆盖更广的临时文件类型
    excluded_extensions: List[str] = Field(default_factory=lambda: [
        ".tmp", ".temp", ".bak", ".log", ".swp", ".cache",
        ".pyc", ".class", ".o", ".obj",
    ])  # 临时文件扩展名(扩展名命中即从交付物中剔除)
    # 交付物最大文件数: 超过此值时按列表末尾截断(保留最近生成的文件)
    max_deliverable_files: int = Field(default=20, ge=1, le=200)  # 交付物最大文件数


class MCPTransport(str, Enum):
    """MCP传输类型枚举"""
    STDIO = "stdio"  # 本地输入输出
    SSE = "sse"  # 流式事件
    STREAMABLE_HTTP = "streamable_http"  # 流式HTTP


class MCPServerAuthScheme(str, Enum):
    """MCP服务鉴权策略枚举(多业务系统接入的策略化凭证管理)

    消费方(mcp_auth.build_auth_headers)按策略决定凭证来源与注入方式:
    - none: 无鉴权,仅透传headers(公共服务,如高德地图)
    - static_headers: 静态凭证,headers中的api-key等原样携带(网关级统一密钥)
    - user_api_key: 用户级API Key注入,业务系统按key绑定的用户身份鉴权/审计
      (B模式: 业务系统自分发用户密钥,管理员在为本平台用户分配MCP时统一配置)
    - service_account: 服务级OAuth2 client_credentials凭证,用于独立信任域系统
      或无用户上下文的后台/定时任务(service_auth提供客户端凭证)
    """
    NONE = "none"
    STATIC_HEADERS = "static_headers"
    USER_API_KEY = "user_api_key"
    SERVICE_ACCOUNT = "service_account"


class MCPServiceAuthConfig(BaseModel):
    """MCP服务级OAuth2客户端凭证配置(auth_scheme=service_account时必填)

    token_endpoint为空时复用平台OIDC issuer的令牌端点(单信任域部署的标准形态);
    指向业务系统自有OAuth服务端时填写其完整token端点URL。
    """
    client_id: str = ""  # OAuth2客户端ID
    client_secret: str = ""  # OAuth2客户端密钥(敏感字段,管理端API不下发)
    scope: Optional[str] = None  # 可选权限范围
    token_endpoint: Optional[str] = None  # 可选令牌端点覆盖(None=平台OIDC issuer)


class MCPServerConfig(BaseModel):
    """MCP服务配置"""
    # 通用配置字段
    transport: MCPTransport = MCPTransport.STREAMABLE_HTTP  # 传输协议
    enabled: bool = True  # 是否开启，默认为True
    description: Optional[str] = None  # 服务器描述
    env: Optional[Dict[str, Any]] = None  # 环境变量配置
    # 鉴权策略(策略化凭证管理,消费方统一读resolved_auth_scheme)
    auth_scheme: MCPServerAuthScheme = MCPServerAuthScheme.NONE
    # user_api_key策略令牌注入头名(None=默认X-MCP-Api-Key,与业务系统MCP密钥校验约定一致)
    auth_token_header: Optional[str] = None
    # service_account策略的OAuth2客户端凭证(其他策略忽略)
    service_auth: Optional[MCPServiceAuthConfig] = None
    # [遗留]是否需要统一身份认证凭证: True等效于auth_scheme=sso_user(已下线)。
    # 保留仅为存量配置/管理端旧客户端兼容,新代码一律使用resolved_auth_scheme
    requires_auth: bool = False

    # stdio配置
    command: Optional[str] = None  # 启用命令
    args: Optional[List[str]] = None  # 命令参数

    # streamable_http&sse配置
    url: Optional[str] = None  # MCP服务URL地址
    headers: Optional[Dict[str, Any]] = None  # MCP服务请求头

    # 权限分类: system(系统公共,所有用户可用) / platform(平台权限,需管理员授权) / user(用户自建,仅本人)
    category: str = "system"
    # 所有者(None=系统/平台全局配置;非空=用户自建配置,仅本人可见可用)
    owner_user_id: Optional[str] = None
    # 平台名称(category=platform时必填)
    platform_name: Optional[str] = None
    # 可缓存工具白名单(bare tool name,如"getDownloadTaskList")
    # 运行时聚合为完整名 mcp_{server_name}_{tool_name} 供 ToolResultCache 匹配
    cacheable_tools: List[str] = Field(default_factory=list)
    # 幂等去重工具白名单(bare tool name,如"getOutboundDetailExport")
    # 运行时聚合为完整名 mcp_{server_name}_{tool_name} 供 IdempotentToolRegistry 匹配
    idempotent_tools: List[str] = Field(default_factory=list)

    # === 调用稳定性配置(P2连接池/熔断消费;None=使用平台级默认值,经管理端UI配置) ===
    # 单次工具调用超时(秒): 覆盖settings.mcp_invoke_timeout_seconds
    invoke_timeout: Optional[int] = Field(None, ge=1, le=3600)
    # 单服务并发上限(背压信号量): 覆盖settings.mcp_max_concurrency
    max_concurrency: Optional[int] = Field(None, ge=1, le=64)

    model_config = ConfigDict(extra="allow")

    @model_validator(mode="after")
    def validate_mcp_server_config(self):
        """校验mcp_server_config的相关信息，包含url+command"""
        # 1.判断transport是否为sse/streamable_http
        if self.transport in [MCPTransport.SSE, MCPTransport.STREAMABLE_HTTP]:
            # 2.这两种模式需要传递url
            if not self.url:
                raise ValueError("在sse或streamable_http模式下必须传递url")

        # 3.判断transport是否为stdio类型
        if self.transport == MCPTransport.STDIO:
            # 4.stdio类型必须传递command
            if not self.command:
                raise ValueError("在stdio模式下必须传递command")

        return self

    @property
    def resolved_auth_scheme(self) -> MCPServerAuthScheme:
        """解析生效鉴权策略(消费方统一读此属性,不直接读auth_scheme/requires_auth)

        解析规则:
        - 显式配置auth_scheme(非none)时以策略为准;
        - auth_scheme为none时向后兼容遗留布尔开关: requires_auth=True映射为
          user_api_key(用户级凭证语义与历史sso_user最接近,存量DB行为语义保持
          "需要用户级凭证"),False映射为none。

        历史说明: sso_user策略(统一身份认证token注入)已按B模式决策移除;存量DB行
        auth_scheme='sso_user'由仓库层回退none并告警,新库直接按user_api_key写入。
        """
        if self.auth_scheme != MCPServerAuthScheme.NONE:
            return self.auth_scheme
        return MCPServerAuthScheme.USER_API_KEY if self.requires_auth else MCPServerAuthScheme.NONE


class MCPConfig(BaseModel):
    """应用MCP配置"""
    mcpServers: Dict[str, MCPServerConfig] = Field(default_factory=dict)

    model_config = ConfigDict(extra="allow", arbitrary_types_allowed=True)


class A2AAuthScheme(str, Enum):
    """A2A出站鉴权策略枚举(委托给远程Agent时的凭证注入方式)

    与MCP侧四策略同构,但语义限定为"本平台作为客户端访问远程Agent"的凭证来源:
    - none: 未配置鉴权,禁止出站委派(安全硬前置,不再默认放行匿名调用)
    - static_headers: auth_config.headers静态请求头原样携带(网关级统一密钥)
    - bearer_token: auth_config.token注入 Authorization: Bearer <token>
    - api_key: auth_config.api_key注入 auth_token_header指定的头(默认X-API-Key)
    """
    NONE = "none"
    STATIC_HEADERS = "static_headers"
    BEARER_TOKEN = "bearer_token"
    API_KEY = "api_key"


class A2AServerConfig(BaseModel):
    """A2A服务配置"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 唯一标识
    base_url: str  # 服务基础URL
    enabled: bool = True  # 服务是否开启
    # 权限分类: system(系统公共) / platform(平台权限,需管理员授权) / user(用户自建,仅本人)
    category: str = "system"
    # 所有者(None=系统/平台全局配置;非空=用户自建配置,仅本人可见可用)
    owner_user_id: Optional[str] = None
    # 平台名称(category=platform时必填)
    platform_name: Optional[str] = None
    # 出站鉴权策略与凭证(凭证随auth_scheme消费,管理端不回显明文)
    auth_scheme: A2AAuthScheme = A2AAuthScheme.NONE
    # api_key策略的令牌头名(None=默认X-API-Key)
    auth_token_header: Optional[str] = None
    # 策略凭证载体: static_headers→{"headers":{...}};bearer_token→{"token":"..."};api_key→{"api_key":"..."}
    auth_config: Dict[str, Any] = Field(default_factory=dict)


class A2AConfig(BaseModel):
    """A2A配置"""
    a2a_servers: List[A2AServerConfig] = Field(default_factory=list)
    # 单次调用/单委派项超时(秒): 原实现复用600s全局httpx超时,单服务抖动会阻塞整轮
    call_timeout_seconds: int = Field(default=300, ge=5, le=1800)
    # 单次并行委派并发上限(借鉴Hermes delegate批次语义,防远端过载)
    delegate_max_concurrency: int = Field(default=5, ge=1, le=20)


class OwnedMCPServerEntry(BaseModel):
    """用户自建MCP服务条目(含所有者展示信息,管理端使用情况视图)"""
    server_name: str
    config: MCPServerConfig
    owner_user_id: str
    owner_username: str = ""
    owner_display_name: Optional[str] = None


class OwnedA2AServerEntry(BaseModel):
    """用户自建A2A服务条目(含所有者展示信息,管理端使用情况视图)"""
    config: A2AServerConfig
    owner_user_id: str
    owner_username: str = ""
    owner_display_name: Optional[str] = None


class ListMCPServerItem(BaseModel):
    """MCP服务列表条目选项(应用层读模型)"""
    server_name: str = ""  # 服务名字
    enabled: bool = True  # 启用状态
    transport: MCPTransport = MCPTransport.STREAMABLE_HTTP  # 传输协议
    tools: List[str] = Field(default_factory=list)  # 工具名字列表


class ListA2AServerItem(BaseModel):
    """A2A服务列表条目选项(应用层读模型)"""
    id: str = ""  # id
    name: str = ""  # 名字
    description: str = ""  # 描述信息
    input_modes: List[str] = Field(default_factory=list)  # 输入模态
    output_modes: List[str] = Field(default_factory=list)  # 输出模态
    streaming: bool = False  # 是否支持流式
    push_notifications: bool = False  # 是否支持推送通知
    enabled: bool = True  # 启用状态


class DeepResearchConfig(BaseModel):
    """深度研究配置"""
    max_depth: int = Field(default=2, ge=1, le=5)  # 最大递归深度
    results_per_search: int = Field(default=5, ge=1, le=20)  # 每轮搜索结果数上限
    max_insights: int = Field(default=20, ge=5, le=100)  # 最大洞察数上限
    time_limit_seconds: int = Field(default=120, ge=30, le=600)  # 总超时(秒)


class SearchConfig(BaseModel):
    """搜索能力配置（缓存+正文抓取+深度研究+DeepSeek原生搜索）"""
    cache_enabled: bool = True  # 是否启用Redis缓存
    cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400)  # 缓存TTL(秒)
    cache_key_prefix: str = "search"  # 缓存key前缀
    # 单页抓取超时(秒): 8s 足以覆盖正常站点首字节,不可达域名不再拖满 15s×3 次
    fetch_timeout: float = Field(default=8, ge=3, le=60)
    # 抓取重试次数: 默认 1 次(共 2 次尝试),避免同一不可达域名反复支超时
    fetch_max_retries: int = Field(default=1, ge=0, le=5)
    fetch_max_chars: int = Field(default=10000, ge=1000, le=50000)  # 正文截断阈值(字符)
    fetch_max_concurrency: int = Field(default=5, ge=1, le=20)  # 并发抓取上限
    # 连接阶段超时下限(秒): 建连/TLS 握手阶段单独限时,黑洞域名秒级失败,
    # 而不是等满整体 fetch_timeout
    fetch_connect_timeout: float = Field(default=5, ge=1, le=30)
    # 域级熔断: 同一域名连续失败达到阈值后,fetch_host_cooldown_seconds 内
    # 直接快速失败(负缓存),避免会话内对同一不可达域名反复支超时
    fetch_host_failure_threshold: int = Field(default=2, ge=1, le=10)
    fetch_host_cooldown_seconds: int = Field(default=120, ge=10, le=3600)
    # 域级黑名单(后缀匹配,如 "example.com" 同时命中 a.example.com);
    # 默认空表示不启用,由运维按出口网络实况外置配置,代码不硬编码具体域名
    fetch_host_denylist: List[str] = Field(default_factory=list)
    # DeepSeek官方Search/Fetch为主引擎(2026-11 CB轮): 与LLM同源API Key,
    # 仅当LLM_API_KEY非空且LLM端点为DeepSeek时生效;失败自动降级SearXNG
    deepseek_search_enabled: bool = True
    deep_research_config: DeepResearchConfig = Field(default_factory=DeepResearchConfig)  # 深度研究配置


class ToolCacheConfig(BaseModel):
    """工具结果缓存配置

    仅缓存白名单中的幂等工具结果,避免重复调用相同工具产生冗余开销。
    默认开启,可通过 enabled=False 关闭。TTL 较短(30min),避免长会话脏数据。

    设计决策: 采用白名单机制而非黑名单,只缓存明确声明可缓存的工具,默认不缓存,确保安全。
    误缓存代价(脏数据持续命中)远高于漏缓存代价(重复调用),白名单机制将风险降至最低。
    """
    enabled: bool = True  # 是否启用工具结果缓存
    ttl_seconds: int = Field(default=1800, ge=60, le=7200)  # 缓存TTL(秒),默认30分钟
    key_prefix: str = "tool"  # 缓存key前缀,用于命名空间隔离
    # 可缓存工具白名单(仅幂等查询类工具,写入/副作用类工具不缓存)
    # 注: MCP工具可缓存白名单已迁移至DB mcp_servers.cacheable_tools(per-server),
    # 运行时由_load_cacheable_mcp_tools_from_db聚合,不在此配置
    cacheable_tools: List[str] = Field(default_factory=lambda: [
        "web_search",           # 搜索结果幂等(同query返回相同结果)
        "deep_research",        # 深度研究结果幂等
        "file_read",            # 文件读取(沙箱内TTL不变)
        "skill_list",           # 技能列表查询
    ])


class IdempotentToolDedupConfig(BaseModel):
    """幂等工具调用去重配置(通用型智能体框架能力)

    防止LLM在长会话中因记忆压缩而重复发起相同参数的幂等写操作(如异步任务发起、
    报表导出、邮件发送等)。与 ToolCacheConfig 互补:
    - ToolCacheConfig 缓存幂等查询结果(读操作)
    - IdempotentToolDedupConfig 去重幂等写操作工具调用,命中时返回上次的调用结果

    通用性设计:
    - 默认白名单为空: 未声明的工具不去重,确保安全;业务方按需在config.yaml中配置
    - 不绑定具体业务语义: 类名/字段/注释均为通用"幂等写操作"抽象,不涉及导出/邮件等业务概念
    - TTL较长(1小时): 覆盖一轮完整会话,避免会话内重复发起造成额外耗时
    """
    enabled: bool = True  # 是否启用心幂等去重
    ttl_seconds: int = Field(default=3600, ge=300, le=14400)  # 去重TTL(秒),默认1小时
    key_prefix: str = "tool_dedup"  # key前缀,用于命名空间隔离
    # 需去重的工具名白名单(YAML降级fallback,与DB聚合白名单合并去重)
    # 注: MCP工具幂等去重白名单已迁移至DB mcp_servers.idempotent_tools(per-server),
    # 运行时由_load_idempotent_mcp_tools_from_db聚合,不在此配置
    idempotent_tools: List[str] = Field(default_factory=list)


class SessionPromptCacheConfig(BaseModel):
    """会话级提示词缓存配置

    持久化MCP搜索/描述结果、Skills技能指南、A2A Agent卡片等提示词片段到Redis,
    避免长会话中LLM上下文压缩遗忘后重复search/describe,降低token消耗。

    设计决策:
    - 默认开启: 提示词缓存为幂等读操作,无副作用风险,默认开启降低token消耗
    - L1内存+L2 Redis两级缓存: L1零延迟覆盖高频场景,L2持久化覆盖实例重建场景
    - TTL对齐会话超时: 默认4小时,覆盖完整会话生命周期
    - 静默降级: Redis异常时降级L1内存,不阻塞主流程
    """
    enabled: bool = True  # 是否启用会话级提示词缓存
    ttl_seconds: int = Field(default=14400, ge=300, le=86400)  # 缓存TTL(秒),默认4小时
    key_prefix: str = "prompt"  # 缓存key前缀,用于命名空间隔离


class AutomationConfig(BaseModel):
    """自动化任务配置

    控制定时任务调度器与执行器行为。默认值保证向后兼容(老config.yaml无此字段时使用默认值)。
    调度器启动失败仅降级记录日志,不阻断应用主流程(§2.6-4)。
    """
    enabled: bool = True  # 总开关, false时调度器不启动、触发接口返回503
    timezone: str = "Asia/Shanghai"  # 调度器默认时区(任务级timezone字段可覆盖)
    misfire_grace_seconds: int = Field(default=300, ge=0, le=3600)  # 漏跑宽限时间(秒)
    execution_timeout_seconds: int = Field(default=7200, ge=60, le=86400)  # 单次执行硬超时(秒)
    history_query_limit: int = Field(default=50, ge=1, le=500)  # 执行历史默认返回条数
    # Q4-B2 webhook同源限流(Redis固定窗口,多副本一致): 防事件风暴打满执行管道;
    # 0表示不限流;Redis异常时降级放行(限流故障不阻断触发)
    webhook_rate_limit_per_minute: int = Field(default=10, ge=0, le=1000)  # 每分钟每任务上限
    webhook_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)  # 窗口时长(秒)
    # Q4-C二级语义过滤: fast档LLM判定事件"是否需要任务行动",无需行动的事件
    # 不触发执行(防心跳/巡检类噪音事件);默认关闭,LLM异常/超时一律放行
    # (过滤组件故障不阻断合法触发,与限流降级哲学一致)
    webhook_semantic_filter_enabled: bool = False
    # Q4 mcp_event常驻订阅: 仅为存在启用mcp_event任务的MCP服务建立长连接
    # (无此类任务时不产生任何连接);关闭后mcp_event任务不再触发
    mcp_event_subscriber_enabled: bool = True
    # 订阅集合reconcile周期(秒): 任务增删/启停在下一周期生效
    mcp_event_reconcile_seconds: int = Field(default=60, ge=10, le=3600)


class ToolExecutionConfig(BaseModel):
    """工具执行策略配置(工具并行执行)

    控制ReActAgent工具并行执行行为。默认关闭以保证向后兼容,
    启用后白名单内工具可并行执行,共享状态工具仍串行。

    设计决策:
    - 默认关闭: 高风险优化,首版不启用,验证后改 enabled=true
    - 黑名单机制: 默认所有工具可并行,仅显式声明的共享状态工具串行
      (与工具结果缓存的白名单机制相反,因为工具并行执行目标是最大化并行收益)
    - 3阶段执行: CALLING→execute→CALLED,保证SSE事件顺序可预测
    """
    enabled: bool = False  # 是否启用并行执行(默认关闭,安全第一)
    max_concurrency: int = Field(default=5, ge=2, le=10)  # 最大并发数
    # 不可并行工具前缀(共享状态,必须串行)
    # 注意: shell_execute 单独按 stateful_tool_arg_keys 参数级隔离,
    # stateful_tool_prefixes 保留 "shell_" 以覆盖 shell_read_output/shell_wait_process 等状态依赖子工具
    stateful_tool_prefixes: List[str] = Field(default_factory=lambda: [
        "shell_",      # 共享 sandbox session(命令依赖前序状态)
        "browser_",    # 共享浏览器实例(单页面焦点)
    ])
    # 不可并行工具全名(写操作,共享文件系统)
    stateful_tool_names: List[str] = Field(default_factory=lambda: [
        "file_write",
        "file_delete",
        "file_move",
        "file_upload",
    ])
    # 参数级隔离工具配置: {tool_name: [arg_key]}
    # 同一 arg_key 值的工具调用串行,不同 arg_key 值的可并行
    # 典型场景: shell_execute 按 session_id 隔离,同 session_id 串行,不同 session_id 可并行
    stateful_tool_arg_keys: Dict[str, List[str]] = Field(default_factory=lambda: {
        "shell_execute": ["session_id"],
    })


class AuthConfig(BaseModel):
    """登录与注册策略配置(超级管理员在系统管理-通用配置中维护)

    控制登录页可用的登录方式和匿名注册渠道。
    至少保留一种登录方式,避免出现无人可登录的锁死状态。
    """
    sso_enabled: bool = True  # 统一身份认证(OIDC SSO)
    phone_login_enabled: bool = True  # 手机号+密码
    email_login_enabled: bool = False  # 邮箱+密码登录
    third_party_enabled: bool = False  # 第三方账号登录(微信/GitHub等,由超管配置平台)
    registration_enabled: bool = False  # 注册总开关，默认关闭
    email_registration_enabled: bool = False  # 邮箱验证码注册，默认关闭
    third_party_registration_enabled: bool = False  # 未绑定第三方身份首次注册，默认关闭
    third_party_contact_requirement: str = Field(
        default="none",
        pattern="^(none|phone|email|phone_or_email)$",
        description="第三方首次注册需验证的联系方式策略",
    )

    @model_validator(mode="after")
    def validate_at_least_one_enabled(self):
        """校验至少启用一种登录方式"""
        if (
            not self.sso_enabled
            and not self.phone_login_enabled
            and not self.email_login_enabled
            and not self.third_party_enabled
        ):
            raise ValueError("至少需要启用一种登录方式")
        return self


class LibraryConfig(BaseModel):
    """资料库配置。

    `default_quota_bytes` 为 0 表示不限制；单用户覆盖值存 drive_user_quotas。
    """
    default_quota_bytes: int = Field(default=0, ge=0)


class AppConfig(BaseModel):
    """应用配置信息，包含Agent配置、MCP配置、A2A配置、搜索配置

    语言模型配置已迁到数据库模型目录（`llm_models` 表），本类不再承载模型字段。
    """
    agent_config: AgentConfig  # Agent通用配置
    # MCP/A2A配置已迁移至DB,此处仅保留默认值供FileAppConfigRepository向后兼容
    mcp_config: MCPConfig = Field(default_factory=MCPConfig)
    a2a_config: A2AConfig = Field(default_factory=A2AConfig)
    search_config: SearchConfig = Field(default_factory=SearchConfig)  # 搜索能力配置，默认值保证向后兼容
    # 文件展示策略配置(外置),默认值保证向后兼容(老config.yaml无此字段时使用默认模式)
    file_presentation_config: FilePresentationConfig = Field(default_factory=FilePresentationConfig)
    # 工具结果缓存配置,默认值保证向后兼容
    tool_cache_config: ToolCacheConfig = Field(default_factory=ToolCacheConfig)
    # 幂等工具调用去重配置(通用型智能体框架能力),默认值保证向后兼容
    idempotent_tool_dedup_config: IdempotentToolDedupConfig = Field(default_factory=IdempotentToolDedupConfig)
    # 会话级提示词缓存配置(MCP/Skills/A2A提示词Redis持久化),默认值保证向后兼容
    session_prompt_cache_config: SessionPromptCacheConfig = Field(default_factory=SessionPromptCacheConfig)
    # 工具并行执行配置,默认关闭保证向后兼容
    tool_execution_config: ToolExecutionConfig = Field(default_factory=ToolExecutionConfig)
    # 自动化任务配置(定时任务/模板任务),默认值保证向后兼容
    automation_config: AutomationConfig = Field(default_factory=AutomationConfig)
    # 登录方式配置(SSO/手机号密码开关),默认值保证向后兼容
    auth_config: AuthConfig = Field(default_factory=AuthConfig)
    # 资料库配置(默认云空间配额),默认值保证向后兼容
    library_config: LibraryConfig = Field(default_factory=LibraryConfig)

    # Pydantic配置，允许传递额外的字段初始化
    model_config = ConfigDict(extra="allow")
