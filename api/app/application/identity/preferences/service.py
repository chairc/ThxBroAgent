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

"""用户助理风格设置服务

设置-个性化的读写用例：读取归一化后的语气/人设设置，校验并保存用户提交的
变更。写入统一落到 ``users.assistant_style``（JSONB），读取侧对脏数据逐字段
回落默认值。
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Mapping

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.core.i18n import localized
from app.core.timeutil import utc_now
from app.domain.identity.models.assistant_style import (
    PERSONA_TEXT_MAX,
    AssistantPersonaPreset,
    AssistantStyle,
    AssistantTone,
    normalize_assistant_style,
    sanitize_persona_text,
)
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)


class AssistantStyleService:
    """助理风格与人设设置服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
        """
        self._uow_factory = uow_factory

    async def get(self, user_id: str) -> AssistantStyle:
        """读取当前用户的风格设置

        Args:
            user_id: 用户 ID

        Returns:
            归一化后的风格设置；未保存过时全为默认值

        Raises:
            NotFoundError: 用户不存在
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
        if user is None:
            raise NotFoundError(localized("User not found"))
        return normalize_assistant_style(user.assistant_style)

    async def update(self, user_id: str, payload: Mapping[str, Any]) -> AssistantStyle:
        """按传入字段更新风格设置（缺省字段保持不变）

        Args:
            user_id: 用户 ID
            payload: 待更新字段，键为 ``tone`` / ``persona_preset`` / ``persona_text``

        Returns:
            更新并保存后的风格设置

        Raises:
            NotFoundError: 用户不存在
            BadRequestError: 语气或人设取值非法、自定义人设文本超长
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if user is None:
                raise NotFoundError(localized("User not found"))
            current = normalize_assistant_style(user.assistant_style)
            updated = self._merge(current, payload)
            user.assistant_style = updated.to_storage()
            await uow.user.save(user)
        logger.info(
            "user[%s] assistant style updated: tone=%s persona=%s custom=%s",
            user_id, updated.tone.value, updated.persona_preset.value,
            bool(updated.persona_text),
        )
        return updated

    @staticmethod
    def _merge(current: AssistantStyle, payload: Mapping[str, Any]) -> AssistantStyle:
        """合并并校验本次提交的字段

        Args:
            current: 当前已保存的设置
            payload: 请求中的待更新字段

        Returns:
            校验后的新设置

        Raises:
            BadRequestError: 取值非法
        """
        tone = current.tone
        if payload.get("tone") is not None:
            raw_tone = str(payload["tone"]).strip().lower()
            try:
                tone = AssistantTone(raw_tone)
            except ValueError:
                raise BadRequestError(
                    localized("Unsupported reply tone: {tone}", tone=raw_tone)
                ) from None

        preset = current.persona_preset
        if payload.get("persona_preset") is not None:
            raw_preset = str(payload["persona_preset"]).strip().lower()
            try:
                preset = AssistantPersonaPreset(raw_preset)
            except ValueError:
                raise BadRequestError(
                    localized("Unsupported persona preset: {preset}", preset=raw_preset)
                ) from None

        text = current.persona_text
        if "persona_text" in payload:
            text = sanitize_persona_text(payload.get("persona_text"))
            if len(text) > PERSONA_TEXT_MAX:
                raise BadRequestError(localized(
                    "Persona description is too long (max {max} characters)",
                    max=PERSONA_TEXT_MAX,
                ))
        if preset is not AssistantPersonaPreset.CUSTOM:
            text = ""

        return AssistantStyle(
            tone=tone,
            persona_preset=preset,
            persona_text=text,
            updated_at=utc_now(),
        )
