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

"""基于 OpenAI SDK 的 OpenAI 兼容协议实现（DeepSeek/GLM/Qwen/Kimi 等通用）。

思考类参数说明（按 LLMConfig 透传，仅部分厂商支持）：
- extra_body.thinking.type: "enabled" 开启思考 / "disabled" 关闭思考
- reasoning_effort: 思考强度，仅思考开启时生效，取值 low/medium/high/max/xhigh
- 思考模式下 assistant 响应可能携带 reasoning_content，工具调用场景需按厂商要求回传

具体调用、请求构建与流式解析由对应 mixin 实现；
tenacity 仅重试网络层错误（429/5xx/超时），语义错误仍由 BaseAgent 处理。
批次50增强：max_retries 可配置 + 503/502 专属退避策略（更长等待给服务端恢复时间）。
"""
import asyncio
import logging
import time
from typing import Optional

from openai import AsyncOpenAI

from app.domain.ports.llm.llm import LLM
from app.domain.app_config.models.app_config import LLMConfig, ThinkingMode, infer_image_support
from app.core.metrics import observe_llm_semaphore_wait
from app.core.config import get_settings
from app.infrastructure.external.llm.http_retry import _WATCHDOG_TIMEOUT_MARGIN_SECONDS
from app.infrastructure.external.llm.openai.invocation import OpenaiLlmInvocationMixin
from app.infrastructure.external.llm.openai.request import OpenaiLlmRequestMixin
from app.infrastructure.external.llm.openai.stream import OpenaiLlmStreamMixin

logger = logging.getLogger(__name__)

# 可重试的 HTTP 状态码：限流与服务端瞬时错误

# reasoning_effort取值被网关拒绝的错误特征(窄匹配,防误伤其他4xx):
# - "1210": 智谱BigModel专用错误码(该模型始终思考,仅支持low/high/max)
# - "reasoning_effort": 参数名出现在错误消息中的通用形态

# tool_choice="required"被网关拒绝的错误特征(窄匹配): 错误消息含参数名本身

# image_url内容被网关拒绝的错误特征(cbfaf8d7根因, 对齐hermes-agent两档语义):
# - 体积/解码类(临时): 请求体被中间设备截断/网关解码严格/图片超限——先降档
#   重压缩重试一次(保多模态能力), 仍拒才升级持久剥离
# - 能力类(持久): 模型/路由不吃图片——本会话直接降级纯文本通道
# 拒图降档参数(hermes turn_recovery收缩重试同款思想): 半预算+半宽,
# 覆盖"512KB预算仍被网关截断"的场景

# 思考模式assistant消息reasoning_content缺失/空串时的回填占位(会话5d1d1967):
# 思考类网关(DeepSeek V4等)要求thinking模式下assistant消息必须回传非空reasoning_content,
# 强制轮(thinking按请求关闭)等场景产生的无rc消息回放时触发400
# "The reasoning_content in the thinking mode must be passed back to the API"。
# 契约文本定义在domain层(app.domain.external.llm),此处沿用导入名以兼容既有引用。

# 502/503(服务不可用)通常需要较长恢复时间,使用更长退避(max=30s)
# 通用可重试错误(429限流/500/504/超时)使用较短退避(max=10s)

# 看门狗裕量(秒): LLM读超时须低于任务无事件看门狗超时该裕量,
# 确保挂死连接由读超时先抛错进入tenacity重试,而非看门狗误杀任务




class OpenAILLM(OpenaiLlmRequestMixin, OpenaiLlmInvocationMixin, OpenaiLlmStreamMixin, LLM):
    """基于 OpenAI SDK 的 OpenAI 兼容协议实现

    适用于 DeepSeek/GLM/Qwen/Kimi 等 OpenAI 兼容服务，通过
    LLMConfig.thinking_mode 控制思考模式开关，开启时按配置传递
    reasoning_effort；调用、请求构建与流式解析分别由 mixin 承担。
    """

    def __init__(self, llm_config: LLMConfig, **kwargs) -> None:
        self._client = AsyncOpenAI(
            base_url=str(llm_config.base_url),
            api_key=llm_config.api_key,
            default_headers=dict(llm_config.extra_headers) or None,
            **kwargs,
        )
        self._model_name = llm_config.model_name
        self._temperature = llm_config.temperature
        self._max_tokens = llm_config.max_tokens
        # 厂商差异请求体参数: 与思考模式参数合并后随请求发送
        self._extra_body = dict(llm_config.extra_body or {})
        # 读超时(批次da330dae): 从LLMConfig读取,默认300s。
        # 流式期间delta持续到达不会触发,仅拦截挂死连接(原3600s硬编码导致
        # 挂死任务需等300s看门狗强制取消,现在超时即抛错走tenacity重试自愈)。
        # 看门狗裕量clamp(会话9843490e实锤): 读超时必须严格小于任务无事件
        # 看门狗超时(task_no_event_timeout_seconds),否则挂死连接由看门狗
        # 先杀("任务执行超时"误杀任务),tenacity重试自愈永不及生效。
        configured_timeout = llm_config.timeout_seconds
        watchdog_ceiling = get_settings().task_no_event_timeout_seconds - _WATCHDOG_TIMEOUT_MARGIN_SECONDS
        if configured_timeout > watchdog_ceiling:
            logger.warning(
                f"LLM read timeout {configured_timeout}s is not below watchdog margin ceiling {watchdog_ceiling}s, "
                f"clamped to {watchdog_ceiling}s so timeout retry self-healing triggers before watchdog"
            )
        self._timeout = max(30, min(configured_timeout, watchdog_ceiling))
        # 由配置显式控制思考模式，不再从模型名推断
        self._thinking_enabled = llm_config.thinking_mode == ThinkingMode.ENABLED
        # thinking=off时不注入extra_body.thinking(第三方/视觉网关兼容):
        # qwen-vl-max/gpt-4o等网关可能拒绝未知body参数返回400
        self._send_thinking_param = llm_config.thinking_mode != ThinkingMode.OFF
        # 始终思考模型(GLM-5.3-Flash系): thinking.type仅支持enabled,disabled会被400拒绝。
        # 配置DISABLED时自愈为等效ENABLED(模型无法关闭,硬关必400中断会话);
        # OFF保持不注入(尊重"不发该参数"意图,服务端默认enabled,安全)
        self._thinking_always_on = llm_config.resolved_thinking_always_on
        if self._thinking_always_on and llm_config.thinking_mode == ThinkingMode.DISABLED:
            logger.warning(
                f"Model {llm_config.model_name} thinking mode cannot be disabled (thinking.type only supports enabled), "
                f"thinking_mode=disabled would be rejected with 400, self-healed to equivalent enabled"
            )
            self._thinking_enabled = True
            self._send_thinking_param = True
        self._reasoning_effort = llm_config.reasoning_effort
        # 运行时参数自愈: reasoning_effort取值被网关拒绝后置位,后续调用不再发送该参数
        # (供应商取值集差异,如GLM-5.3-Flash仅支持low/high/max,DeepSeek的medium会被400拒绝)
        self._reasoning_effort_rejected = False
        # 运行时参数自愈: tool_choice="required"被网关拒绝后置位,后续调用不再发送
        # (回退到思考模式下的自主决策模式,与_reasoning_effort_rejected同模式)
        self._tool_choice_rejected = False
        # 运行时图片自愈(cbfaf8d7): image_url内容被网关400拒绝后置位,
        # 后续调用剥离全部image_url块(文本标记替换)重发,会话不中断;
        # 覆盖误配/网关解码严格/请求体被中间设备截断等一切图片侧400根因
        self._images_rejected = False
        # 图片降档一次性标志(hermes两档语义): 体积类拒图先半预算重压缩重试
        # 一次(保多模态能力), 仍拒才升级_images_rejected持久剥离
        self._image_downscale_done = False
        # 批次50: max_retries可配置(从LLMConfig读取,默认5次)
        self._max_retries = llm_config.max_retries
        # 是否支持图像输入(多模态): 三态配置在此解析为最终布尔(auto→注册表按模型名推断)
        self._supports_image_input = llm_config.resolved_image_support
        # 显式声明与注册表推断冲突时告警(不改值,运维决定权),便于排查多模态误配:
        # 如显式true配在纯文本模型上→运行期image_url 400;显式false配在视觉模型上→图片能力静默失效
        if isinstance(llm_config.supports_image_input, bool):
            inferred = infer_image_support(llm_config.model_name)
            if llm_config.supports_image_input != inferred:
                logger.warning(
                    f"supports_image_input explicitly declared as {llm_config.supports_image_input}, "
                    f"which conflicts with registry inference ({inferred}) for model {llm_config.model_name}, "
                    f"explicit declaration takes precedence; revert to 'auto' in the UI if misconfigured"
                )
        # 并发限流: 每个LLM实例独立信号量(max_concurrency=0时不限制)
        # 信号量仅在_invoke_once/astream实际API调用期间持有,重试等待期间释放
        self._semaphore: Optional[asyncio.Semaphore] = (
            asyncio.Semaphore(llm_config.max_concurrency)
            if llm_config.max_concurrency > 0
            else None
        )
        # T5.1跨worker分布式信号量: 全局共享max_concurrency预算(对齐上游RPM配额);
        # key含模型与容量: 同模型同容量共享预算,不同容量各自独立(主/规划分档语义)
        self._dist_semaphore = None
        if (llm_config.max_concurrency > 0
                and get_settings().llm_distributed_semaphore_enabled):
            from app.infrastructure.storage.distributed_semaphore import (
                DistributedSemaphore,
            )
            self._dist_semaphore = DistributedSemaphore(
                key=f"llm_sem:{llm_config.model_name}:{llm_config.max_concurrency}",
                capacity=llm_config.max_concurrency,
            )

    async def _acquire_slot(self, op: str):
        """获取LLM并发槽位(分布式优先,Redis异常/开关关闭回退进程内),记录排队等待

        Returns:
            DistributedLease或None(None=进程内/无限制路径,release对称处理)
        """
        if self._dist_semaphore is not None:
            start = time.monotonic()
            lease = await self._dist_semaphore.acquire()
            observe_llm_semaphore_wait(op, time.monotonic() - start)
            return lease
        if self._semaphore is not None:
            start = time.monotonic()
            await self._semaphore.acquire()
            observe_llm_semaphore_wait(op, time.monotonic() - start)
            return None
        return None

    async def _release_slot(self, lease) -> None:
        """释放LLM并发槽位(与_acquire_slot对称;lease=None时释放进程内信号量)"""
        if self._dist_semaphore is not None:
            await self._dist_semaphore.release(lease)
            return
        if self._semaphore is not None:
            self._semaphore.release()











    @property
    def model_name(self) -> str:
        """模型名称
        """
        return self._model_name

    @property
    def temperature(self) -> float:
        """温度参数
        """
        return self._temperature

    @property
    def max_tokens(self) -> int:
        """最大令牌数
        """
        return self._max_tokens

    @property
    def supports_images(self) -> bool:
        """是否支持图像输入(多模态): false时工具结果截图不构建image_url块"""
        return self._supports_image_input

    @property
    def thinking_enabled(self) -> bool:
        """是否配置开启思考模式: false时reasoning_content属供应商强制返回
        (如GLM-5.3-Flash始终思考),调用方不应作为思考过程推送给用户"""
        return self._thinking_enabled





