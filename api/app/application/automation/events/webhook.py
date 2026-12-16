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

"""Webhook 事件触发子域：来源校验、静默时段与直投/执行分流。"""
from app.application.errors.exceptions import NotFoundError, TooManyRequestsError, ValidationError
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.automation.models.automation import ExecutionStatus, ScheduleType, ScheduledTask, TaskExecution, TaskType, TriggerType
from datetime import datetime
from typing import Optional
from app.application.automation.base import logger
from app.core.i18n import localized


class WebhookEventMixin:
    """Webhook 事件触发子域：来源校验、静默时段与直投/执行分流。"""

    async def trigger_webhook(
            self,
            task_id: str,
            raw_body: bytes,
            signature: str,
            timestamp: str,
            source_ip: Optional[str] = None,
    ) -> TaskExecution:
        """Q4事件触发: webhook任务一站式验签触发(HMAC-SHA256(raw_body)+时间窗防重放)

        鉴权语义: 归属校验由签名承担(密钥仅属主持有),本方法校验
        存在性/类型/启停/签名/时间窗;不存在或类型不符统一404(防任务枚举),
        验签失败/窗口外/停用抛ValidationError(HTTP 422,不泄露差异化信息)。
        payload渲染: raw_body解析为JSON追加到任务指令后(截断2000字符防膨胀);
        触发执行复用既有SCHEDULED管道(会话创建/重叠保护)。

        Args:
            task_id: 任务 ID
            raw_body: 原始请求体
            signature: 签名
            timestamp: 时间戳
            source_ip: 来源 IP
        """
        from app.core.metrics import AUTOMATION_WEBHOOK_REQUESTS

        def _reject(result: str, message: str):
            AUTOMATION_WEBHOOK_REQUESTS.labels(result=result).inc()
            return ValidationError(message)

        async with self._uow_factory() as uow:
            task = await uow.scheduled_task.get_by_id(task_id)
        if task is None or task.schedule_type != ScheduleType.WEBHOOK:
            AUTOMATION_WEBHOOK_REQUESTS.labels(result="not_found").inc()
            raise NotFoundError(localized("Webhook task [{task_id}] not found", task_id=task_id))
        if not task.enabled:
            AUTOMATION_WEBHOOK_REQUESTS.labels(result="disabled").inc()
            raise ValidationError(localized("Webhook task [{task_id}] is disabled", task_id=task_id))

        # 记录类文案跟随任务指令语言(开关关闭时为None,保持中文原文)
        language = (
            resolve_working_language(task.message)
            if is_reply_language_enabled() else None
        )

        # 1.时间窗校验(±300s,防重放): 时间戳缺失/非法/超窗一律拒绝
        import time as _time
        try:
            ts = int(timestamp)
        except (TypeError, ValueError):
            raise _reject("expired", "webhook时间戳缺失或非法")
        if abs(_time.time() - ts) > 300:
            raise _reject("expired", "webhook时间戳超出允许窗口(±300s)")

        # 2.HMAC-SHA256验签(密钥缺失视为配置缺陷,拒绝而非放行)
        import hmac as _hmac
        import hashlib as _hashlib
        if not task.webhook_secret or not signature:
            raise _reject("bad_signature", "webhook签名校验失败")
        expected = _hmac.new(
            task.webhook_secret.encode("utf-8"), raw_body, _hashlib.sha256
        ).hexdigest()
        if not _hmac.compare_digest(expected, signature):
            raise _reject("bad_signature", "webhook签名校验失败")

        # 2.5 Q4来源白名单: 配置了CIDR时仅接受白名单内来源(空=不限制)
        if not self._source_ip_allowed(task, source_ip):
            logger.warning(
                f"webhook task[{task_id}] source IP[{source_ip}] not in whitelist, rejected"
            )
            raise _reject("source_denied", "webhook来源IP不在白名单内")

        # 2.6 Q4静默时段: 窗口内事件不触发(返回SKIPPED,不消耗限流额度)
        if self._in_quiet_hours(task):
            AUTOMATION_WEBHOOK_REQUESTS.labels(result="quiet_hours").inc()
            now = datetime.now()
            logger.info(f"webhook task[{task_id}] in silent period, event skipped")
            return TaskExecution(
                task_id=task_id, task_type=TaskType.SCHEDULED,
                task_name=task.name, user_id=task.user_id,
                trigger_type=TriggerType.WEBHOOK,
                status=ExecutionStatus.SKIPPED,
                error=pick_localized(
                    "当前处于任务静默时段,事件未触发",
                    "The task is in its quiet hours; the event was not triggered",
                    language,
                ),
                started_at=now, finished_at=now,
            )

        # 3.Q4-B2同源限流(Redis固定窗口,多副本一致): 验签通过后防事件风暴;
        #    Redis异常降级放行(限流组件故障不阻断合法触发),0=不限流
        limit = getattr(self._config, "webhook_rate_limit_per_minute", 10)
        window = getattr(self._config, "webhook_rate_limit_window_seconds", 60)
        if limit > 0:
            try:
                from app.domain.ports.runtime.providers import get_redis
                bucket = int(_time.time()) // window
                key = f"webhook_rl:{task_id}:{bucket}"
                count = await get_redis().client.incr(key)
                if count == 1:
                    await get_redis().client.expire(key, window)
                if count > limit:
                    AUTOMATION_WEBHOOK_REQUESTS.labels(result="rate_limited").inc()
                    raise TooManyRequestsError(
                        localized("Webhook task [{task_id}] exceeded the rate limit ({limit} times/{window}s), please try again later", task_id=task_id, limit=limit, window=window)
                    )
            except TooManyRequestsError:
                raise
            except Exception as rl_err:
                logger.warning(f"webhook rate limit check error (degraded to allow): task={task_id}, err={rl_err}")

        # 4.验签通过: payload渲染并触发(复用既有执行管道)
        payload = None
        if raw_body:
            import json as _json
            try:
                payload = _json.loads(raw_body)
            except ValueError:
                payload = {"raw": raw_body.decode("utf-8", errors="replace")[:500]}
        message_override = task.message
        if payload:
            payload_text = _json.dumps(payload, ensure_ascii=False)[:2000]
            message_override = (
                f"{task.message}\n\n"
                + pick_localized(
                    "[webhook触发事件数据]",
                    "[webhook event data]",
                    language,
                )
                + f"\n{payload_text}"
            )
        # Q5例程绑定: 以例程模板渲染替代静态指令(payload顶层键值+时间变量填槽,
        # 缺失槽保留占位并附注);渲染降级(例程停用/缺失)回落上方静态message
        if task.routine_id:
            rendered = await self._render_routine_for_webhook(task.routine_id, payload)
            if rendered:
                message_override = rendered
        AUTOMATION_WEBHOOK_REQUESTS.labels(result="verified").inc()

        # 5.Q4-C二级语义过滤(fast档LLM判定事件是否需要行动,默认关闭):
        #    判定"忽略"的噪音事件(心跳/巡检正常/无变化)不触发执行,以SKIPPED
        #    哨兵返回(不落库,与重叠保护同语义);LLM异常/超时一律放行(fail-open)
        if (
            getattr(self._config, "webhook_semantic_filter_enabled", False)
            and getattr(self, "_semantic_filter", None) is not None
            and payload
        ):
            should_act, reason = await self._semantic_filter.should_act(
                task_name=task.name, task_message=task.message,
                payload_text=payload_text,
            )
            if not should_act:
                AUTOMATION_WEBHOOK_REQUESTS.labels(result="filtered").inc()
                logger.info(
                    f"webhook task[{task_id}] event skipped by semantic filter: {reason}"
                )
                now = datetime.now()
                return TaskExecution(
                    task_id=task_id, task_type=TaskType.SCHEDULED,
                    task_name=task.name, user_id=task.user_id,
                    trigger_type=TriggerType.WEBHOOK,
                    status=ExecutionStatus.SKIPPED,
                    error=pick_localized(
                        f"事件被语义过滤判定无需行动: {reason}",
                        f"The semantic filter determined no action is needed: {reason}",
                        language,
                    ),
                    started_at=now, finished_at=now,
                )

        # 5.Q4-B3事件直通: 配置了直通会话时注入既有会话续接(而非新建会话);
        #    会话须归属同任务属主(防跨用户注入),校验失败降级走新建会话管道
        direct_session_id = (task.webhook_direct_session_id or "").strip()
        if direct_session_id:
            injected = await self._try_direct_session_inject(
                task, direct_session_id, message_override,
            )
            if injected is not None:
                return injected
            logger.warning(
                f"webhook task[{task_id}] direct session[{direct_session_id}] injection failed, degraded to creating new session"
            )

        execution = await self._executor.trigger(
            task_type=TaskType.SCHEDULED,
            task_id=task_id,
            trigger_type=TriggerType.WEBHOOK,
            message_override=message_override,
        )
        logger.info(f"webhook triggered task[{task_id}] succeeded: execution={execution.id}")
        return execution

    @staticmethod
    def _source_ip_allowed(task: ScheduledTask, source_ip: Optional[str]) -> bool:
        """来源IP白名单校验(空名单=不限制;非法CIDR忽略并告警)"""
        import ipaddress as _ipaddress

        cidrs = task.webhook_allowed_cidrs or []
        if not cidrs:
            return True
        if not source_ip:
            return False
        try:
            ip = _ipaddress.ip_address(source_ip)
        except ValueError:
            return False
        for cidr in cidrs:
            try:
                network = _ipaddress.ip_network(str(cidr), strict=False)
            except ValueError:
                logger.warning(f"task[{task.id}] source whitelist has invalid CIDR (ignored): {cidr}")
                continue
            if ip.version == network.version and ip in network:
                return True
        return False
