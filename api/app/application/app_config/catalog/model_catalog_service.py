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

"""模型目录应用服务。

承载官方模型与个人模型的 CRUD、默认互斥、启停、可用列表组装与探活；
权限与密钥展示在服务层收口，路由只做参数与响应映射。
"""
import asyncio
import logging
import math
import time
from datetime import date
from typing import Callable, Dict, List, Literal, Optional

from pydantic import BaseModel

from app.application.app_config.catalog.base_url_guard import (
    UnsafeBaseURLError,
    validate_base_url,
)
from app.application.errors.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.core.i18n import localized
from app.domain.app_config.models.app_config import LLMConfig, ThinkingMode
from app.domain.app_config.models.llm_model import (
    MODEL_PARAM_KEYS,
    LLMModel,
    ModelProbeResult,
    ModelScope,
    ModelUsageSnapshot,
)
from app.domain.ports.runtime.providers import create_llm
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# 探活参数：最短时间与最小输出，快速验证鉴权/地址/模型
_PROBE_TIMEOUT_SECONDS = 15
_PROBE_MAX_TOKENS = 16
_REASONING_EFFORTS = {"low", "medium", "high", "max", "xhigh"}
_THINKING_MODES = {"enabled", "disabled", "off"}

# 问题分类模型（轻量 fast 档）在 llm_models 中的角色标记
_CLASSIFICATION_ROLE = "fast"


class AdminModelEntry(BaseModel):
    """管理端模型条目（含个人模型所有者展示信息）"""

    model: LLMModel
    owner_username: Optional[str] = None
    owner_email: Optional[str] = None


class ChatModelEntry(BaseModel):
    """聊天选择器模型条目"""

    model: LLMModel
    quota: Optional[ModelUsageSnapshot] = None


class ChatModelCatalog(BaseModel):
    """聊天可用模型目录"""

    official: List[ChatModelEntry] = []
    personal: List[ChatModelEntry] = []
    default_model_id: Optional[str] = None


def _validate_params(params: Dict) -> Dict:
    """校验并归一化模型参数白名单

    Args:
        params: 原始参数

    Raises:
        BadRequestError: 出现未知键或取值越界
    """
    raw = dict(params or {})
    unknown = sorted(set(raw) - MODEL_PARAM_KEYS)
    if unknown:
        raise BadRequestError(
            localized("Unsupported model parameters: {keys}", keys=", ".join(unknown))
        )

    normalized: Dict = {}
    if "temperature" in raw:
        try:
            temperature = float(raw["temperature"])
        except (TypeError, ValueError) as e:
            raise BadRequestError("temperature must be a number") from e
        if not 0 <= temperature <= 2:
            raise BadRequestError("temperature must be between 0 and 2")
        normalized["temperature"] = temperature
    if "reasoning_effort" in raw:
        effort = str(raw["reasoning_effort"])
        if effort not in _REASONING_EFFORTS:
            raise BadRequestError("reasoning_effort is invalid")
        normalized["reasoning_effort"] = effort
    if "thinking_mode" in raw:
        mode = str(raw["thinking_mode"]).strip().lower()
        if mode not in _THINKING_MODES:
            raise BadRequestError("thinking_mode is invalid")
        normalized["thinking_mode"] = mode
    if "max_retries" in raw:
        retries = int(raw["max_retries"])
        if not 1 <= retries <= 10:
            raise BadRequestError("max_retries must be between 1 and 10")
        normalized["max_retries"] = retries
    if "timeout_seconds" in raw:
        timeout = int(raw["timeout_seconds"])
        if not 30 <= timeout <= 3600:
            raise BadRequestError("timeout_seconds must be between 30 and 3600")
        normalized["timeout_seconds"] = timeout
    if "max_concurrency" in raw:
        concurrency = int(raw["max_concurrency"])
        if concurrency < 0:
            raise BadRequestError("max_concurrency must not be negative")
        normalized["max_concurrency"] = concurrency
    if "credit_multiplier" in raw:
        try:
            multiplier = float(raw["credit_multiplier"])
        except (TypeError, ValueError) as e:
            raise BadRequestError("credit_multiplier must be a number") from e
        if not math.isfinite(multiplier) or multiplier < 0:
            raise BadRequestError("credit_multiplier must be 0 or greater")
        normalized["credit_multiplier"] = multiplier
    if "cached_token_weight" in raw:
        try:
            weight = float(raw["cached_token_weight"])
        except (TypeError, ValueError) as e:
            raise BadRequestError("cached_token_weight must be a number") from e
        if not math.isfinite(weight) or not 0 <= weight <= 1:
            raise BadRequestError("cached_token_weight must be between 0 and 1")
        normalized["cached_token_weight"] = weight
    for key in ("extra_headers", "extra_body"):
        if key in raw:
            value = raw[key]
            if value is None:
                continue
            if not isinstance(value, dict):
                raise BadRequestError(f"{key} must be an object")
            normalized[key] = dict(value)
    if "derived_role" in raw:
        normalized["derived_role"] = str(raw["derived_role"])
    return normalized


class ModelCatalogService:
    """模型目录服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            allow_private_base_url: bool = False,
            personal_model_limit: int = 20,
    ) -> None:
        """构造函数

        Args:
            uow_factory: UoW 工厂
            allow_private_base_url: 是否允许私网 Base URL
            personal_model_limit: 个人模型数量上限（0=不限）
        """
        self._uow_factory = uow_factory
        self._allow_private_base_url = allow_private_base_url
        self._personal_model_limit = personal_model_limit

    # ==================== 查询 ====================

    async def list_models(
            self, scope: Literal["all", "official", "personal"] = "all",
    ) -> List[AdminModelEntry]:
        """管理端模型列表（含个人模型所有者信息）

        Args:
            scope: 过滤范围
        """
        async with self._uow_factory() as uow:
            if scope == "official":
                models = [
                    model for model in await uow.llm_model.list_by_scope(ModelScope.OFFICIAL)
                    if not model.resolved_role
                ]
            elif scope == "personal":
                models = await uow.llm_model.list_by_scope(ModelScope.PERSONAL)
                models = [m for m in models if m.owner_user_id]
            else:
                models = [
                    model for model in await uow.llm_model.list_all()
                    if not model.resolved_role
                ]
            entries: List[AdminModelEntry] = []
            for model in models:
                owner_username = owner_email = None
                if model.owner_user_id:
                    owner = await uow.user.get_by_id(model.owner_user_id)
                    if owner is not None:
                        owner_username = owner.username
                        owner_email = owner.email
                entries.append(AdminModelEntry(
                    model=model,
                    owner_username=owner_username,
                    owner_email=owner_email,
                ))
            return entries

    async def list_personal(self, user_id: str) -> List[LLMModel]:
        """用户个人模型列表

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.llm_model.list_by_scope(ModelScope.PERSONAL, user_id)

    async def list_available_chat_models(self, user_id: str) -> ChatModelCatalog:
        """组装聊天选择器可用模型（官方含当日配额用量）

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            official = [
                model for model in await uow.llm_model.list_enabled_official()
                if not model.resolved_role
            ]
            personal = await uow.llm_model.list_by_scope(ModelScope.PERSONAL, user_id)
            personal = [m for m in personal if m.enabled and not m.resolved_role]
            usage = await uow.llm_usage.list_snapshots(
                user_id, date.today(), [m.id for m in official],
            )

        official_entries = [
            ChatModelEntry(model=model, quota=usage.get(model.id, ModelUsageSnapshot()))
            for model in official
        ]
        personal_entries = [ChatModelEntry(model=model) for model in personal]
        default_id = self._pick_default(personal_entries, official_entries)
        return ChatModelCatalog(
            official=official_entries,
            personal=personal_entries,
            default_model_id=default_id,
        )

    @staticmethod
    def _pick_default(
            personal: List[ChatModelEntry], official: List[ChatModelEntry],
    ) -> Optional[str]:
        """按个人默认 → 官方默认 → 首个可用官方的顺序选默认模型

        Args:
            personal: 个人模型条目
            official: 官方模型条目
        """
        for entry in personal:
            if entry.model.is_default:
                return entry.model.id
        for entry in official:
            if entry.model.is_default:
                return entry.model.id
        return official[0].model.id if official else (
            personal[0].model.id if personal else None
        )

    # ==================== 官方模型 ====================

    async def create_official(self, payload: LLMModel) -> LLMModel:
        """新建官方模型

        Args:
            payload: 模型配置（scope/owner 由服务强制覆盖）
        """
        await self._prepare_model(payload)
        if payload.resolved_role:
            raise BadRequestError(localized(
                "Role models must be managed through the classification model settings"
            ))
        async with self._uow_factory() as uow:
            if await uow.llm_model.get_by_display_name(payload.display_name, ModelScope.OFFICIAL):
                raise BadRequestError(localized("Official model name already exists"))
            payload.scope = ModelScope.OFFICIAL
            payload.owner_user_id = None
            payload.api_key_hint = None
            # 角色模型不参与“首个官方模型自动默认”，避免分类模型被当作问答默认
            first = not any(
                not model.resolved_role
                for model in await uow.llm_model.list_by_scope(ModelScope.OFFICIAL)
            )
            await uow.llm_model.create(payload)
            if payload.is_default or first:
                await uow.llm_model.set_default(payload.id)
            created = await uow.llm_model.get(payload.id)
            if created is None:
                raise NotFoundError(localized("Model not found"))
            return created

    async def update_official(self, model_id: str, payload: LLMModel) -> LLMModel:
        """更新官方模型

        Args:
            model_id: 模型 ID
            payload: 更新内容（api_key 为空表示保持原值）
        """
        await self._prepare_model(payload)
        async with self._uow_factory() as uow:
            existing = await uow.llm_model.get(model_id)
            if existing is None:
                raise NotFoundError(localized("Model not found"))
            if existing.scope is not ModelScope.OFFICIAL:
                raise ForbiddenError(localized("Operation not allowed for this model"))
            duplicate = await uow.llm_model.get_by_display_name(
                payload.display_name, ModelScope.OFFICIAL,
            )
            if duplicate is not None and duplicate.id != model_id:
                raise BadRequestError(localized("Official model name already exists"))
            existing_role = existing.resolved_role
            if payload.resolved_role and not existing_role:
                raise BadRequestError(localized(
                    "Role models must be managed through the classification model settings"
                ))
            if existing_role:
                # 角色记录不允许通过问答模型接口改变角色，也不得成为默认
                payload.params = dict(payload.params or {})
                payload.params["derived_role"] = existing_role
                payload.is_default = False
            payload.id = model_id
            payload.scope = ModelScope.OFFICIAL
            payload.owner_user_id = None
            await uow.llm_model.update(payload)
            updated = await uow.llm_model.get(model_id)
            if updated is None:
                raise NotFoundError(localized("Model not found"))
            return updated

    async def delete_model(self, model_id: str) -> None:
        """删除模型（管理员；个人模型删除属于合规处置）

        Args:
            model_id: 模型 ID
        """
        async with self._uow_factory() as uow:
            if await uow.llm_model.get(model_id) is None:
                raise NotFoundError(localized("Model not found"))
            await uow.llm_model.delete(model_id)

    async def set_enabled(self, model_id: str, enabled: bool) -> None:
        """启停模型（管理员）

        Args:
            model_id: 模型 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            if await uow.llm_model.get(model_id) is None:
                raise NotFoundError(localized("Model not found"))
            await uow.llm_model.set_enabled(model_id, enabled)

    async def set_default(self, model_id: str) -> None:
        """设为同范围默认模型（管理员）

        Args:
            model_id: 模型 ID
        """
        async with self._uow_factory() as uow:
            model = await uow.llm_model.get(model_id)
            if model is None:
                raise NotFoundError(localized("Model not found"))
            if model.resolved_role:
                raise BadRequestError(localized("Role models cannot be set as default"))
            await uow.llm_model.set_default(model_id)

    # ==================== 问题分类模型 ====================

    @staticmethod
    async def _find_classification(uow: IUnitOfWork) -> Optional[LLMModel]:
        """在官方模型中查找问题分类（fast）角色记录

        Args:
            uow: 工作单元
        """
        models = await uow.llm_model.list_by_scope(ModelScope.OFFICIAL)
        return next(
            (model for model in models if model.resolved_role == _CLASSIFICATION_ROLE),
            None,
        )

    async def get_classification_model(self) -> Optional[LLMModel]:
        """读取问题分类模型（未配置返回 None，由调用方按主模型派生展示）"""
        async with self._uow_factory() as uow:
            return await self._find_classification(uow)

    async def save_classification_model(self, payload: LLMModel) -> LLMModel:
        """新建或更新问题分类模型

        固定为 official + ``derived_role=fast``，并强制关闭思考、压低推理强度；
        角色记录不参与默认模型，也不能通过问答模型接口管理。

        Args:
            payload: 模型配置（api_key 留空表示保持原密钥）
        """
        await self._prepare_model(payload)
        payload.scope = ModelScope.OFFICIAL
        payload.owner_user_id = None
        payload.is_default = False
        payload.api_key_hint = None
        # supports_thinking=True + thinking_mode=disabled：与主模型派生快档语义一致
        payload.supports_thinking = True
        payload.params = dict(payload.params or {})
        payload.params.update({
            "derived_role": _CLASSIFICATION_ROLE,
            "thinking_mode": ThinkingMode.DISABLED.value,
            "reasoning_effort": "low",
        })
        async with self._uow_factory() as uow:
            existing = await self._find_classification(uow)
            duplicate = await uow.llm_model.get_by_display_name(
                payload.display_name, ModelScope.OFFICIAL,
            )
            if duplicate is not None and (existing is None or duplicate.id != existing.id):
                raise BadRequestError(localized("Official model name already exists"))
            if existing is not None:
                payload.id = existing.id
                await uow.llm_model.update(payload)
                model_id = existing.id
            else:
                await uow.llm_model.create(payload)
                model_id = payload.id
            saved = await uow.llm_model.get(model_id)
        if saved is None:
            raise NotFoundError(localized("Model not found"))
        return saved

    async def delete_classification_model(self) -> bool:
        """删除问题分类模型（不存在时幂等返回 False，回退主模型派生）"""
        async with self._uow_factory() as uow:
            existing = await self._find_classification(uow)
            if existing is None:
                return False
            await uow.llm_model.delete(existing.id)
            return True

    # ==================== 个人模型 ====================

    async def create_personal(self, user_id: str, payload: LLMModel) -> LLMModel:
        """新建个人模型（强制归属当前用户并校验数量上限）

        Args:
            user_id: 用户 ID
            payload: 模型配置
        """
        await self._prepare_model(payload)
        async with self._uow_factory() as uow:
            if self._personal_model_limit > 0:
                count = await uow.llm_model.count_by_owner(user_id)
                if count >= self._personal_model_limit:
                    raise BadRequestError(localized(
                        "Personal model limit reached ({limit})",
                        limit=self._personal_model_limit,
                    ))
            if await uow.llm_model.get_by_display_name(
                    payload.display_name, ModelScope.PERSONAL, user_id):
                raise BadRequestError(localized("Model name already exists"))
            payload.scope = ModelScope.PERSONAL
            payload.owner_user_id = user_id
            payload.daily_request_limit = 0
            payload.daily_token_limit = 0
            payload.api_key_hint = None
            first = not (await uow.llm_model.list_by_scope(ModelScope.PERSONAL, user_id))
            await uow.llm_model.create(payload)
            if payload.is_default or first:
                await uow.llm_model.set_default(payload.id)
            created = await uow.llm_model.get(payload.id)
            if created is None:
                raise NotFoundError(localized("Model not found"))
            return created

    async def update_personal(
            self, user_id: str, model_id: str, payload: LLMModel,
    ) -> LLMModel:
        """更新个人模型（归属校验）

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            payload: 更新内容（api_key 为空表示保持原值）
        """
        await self._prepare_model(payload)
        async with self._uow_factory() as uow:
            existing = await self._get_owned_personal(uow, user_id, model_id)
            duplicate = await uow.llm_model.get_by_display_name(
                payload.display_name, ModelScope.PERSONAL, user_id,
            )
            if duplicate is not None and duplicate.id != model_id:
                raise BadRequestError(localized("Model name already exists"))
            payload.id = model_id
            payload.scope = ModelScope.PERSONAL
            payload.owner_user_id = existing.owner_user_id
            payload.daily_request_limit = 0
            payload.daily_token_limit = 0
            await uow.llm_model.update(payload)
            updated = await uow.llm_model.get(model_id)
            if updated is None:
                raise NotFoundError(localized("Model not found"))
            return updated

    async def delete_personal(self, user_id: str, model_id: str) -> None:
        """删除个人模型

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
        """
        async with self._uow_factory() as uow:
            await self._get_owned_personal(uow, user_id, model_id)
            await uow.llm_model.delete(model_id)

    async def set_personal_default(self, user_id: str, model_id: str) -> None:
        """设为个人默认模型

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
        """
        async with self._uow_factory() as uow:
            await self._get_owned_personal(uow, user_id, model_id)
            await uow.llm_model.set_default(model_id)

    async def set_personal_enabled(
            self, user_id: str, model_id: str, enabled: bool,
    ) -> None:
        """启停个人模型

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            await self._get_owned_personal(uow, user_id, model_id)
            await uow.llm_model.set_enabled(model_id, enabled)

    # ==================== 探活 ====================

    async def probe(self, model: LLMModel) -> ModelProbeResult:
        """最小探活调用（不写库）

        Args:
            model: 待测模型配置
        """
        if not model.api_key.strip():
            return ModelProbeResult(success=False, message=localized("API key is not configured"))
        try:
            await validate_base_url(
                model.base_url, allow_private=self._allow_private_base_url,
            )
        except UnsafeBaseURLError as e:
            return ModelProbeResult(success=False, message=str(e))

        config: LLMConfig = model.to_llm_config()
        config.max_tokens = min(config.max_tokens, _PROBE_MAX_TOKENS)
        config.max_retries = 1
        config.max_concurrency = 0

        start = time.monotonic()
        try:
            llm = create_llm(config)
            await asyncio.wait_for(
                llm.invoke(messages=[{"role": "user", "content": "ping"}]),
                timeout=_PROBE_TIMEOUT_SECONDS,
            )
            latency_ms = int((time.monotonic() - start) * 1000)
            return ModelProbeResult(
                success=True,
                message=localized("Connection succeeded"),
                latency_ms=latency_ms,
            )
        except asyncio.TimeoutError:
            return ModelProbeResult(
                success=False,
                message=localized("Connection timed out after {seconds}s", seconds=_PROBE_TIMEOUT_SECONDS),
            )
        except Exception as e:
            logger.warning("Model probe failed: model=%s err=%s", model.model_name, e)
            return ModelProbeResult(success=False, message=str(e))

    async def probe_with_saved_key(
            self,
            model: LLMModel,
            model_id: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> ModelProbeResult:
        """探活模型配置；未填写密钥时复用已保存模型的密钥

        编辑已有模型时前端不回显明文密钥，表单中的 ``api_key`` 为空；
        此时按 ``model_id`` 读取库中密钥后探活，避免要求用户重复输入。

        Args:
            model: 表单中的模型配置
            model_id: 已保存模型 ID（可选）
            owner_user_id: 个人模型归属校验用户（可选；管理端不传）

        Returns:
            探活结果

        Raises:
            NotFoundError: 指定的已保存模型不存在
            ForbiddenError: 个人模型不属于当前用户
        """
        if not model.api_key.strip() and model_id:
            async with self._uow_factory() as uow:
                stored = await uow.llm_model.get(model_id)
            if stored is None:
                raise NotFoundError(localized("Model not found"))
            if owner_user_id is not None and (
                stored.scope is not ModelScope.PERSONAL
                or stored.owner_user_id != owner_user_id
            ):
                raise ForbiddenError(localized("No permission to access this model"))
            model.api_key = stored.api_key
        return await self.probe(model)

    # ==================== 内部辅助 ====================

    async def _prepare_model(self, payload: LLMModel) -> None:
        """校验名称、地址与参数（原地归一化）

        Args:
            payload: 模型配置

        Raises:
            BadRequestError: 名称为空或参数非法
            UnsafeBaseURLError: Base URL 不安全
        """
        payload.display_name = (payload.display_name or "").strip()[:128]
        if not payload.display_name:
            raise BadRequestError(localized("Model display name is required"))
        payload.model_name = (payload.model_name or "").strip()
        if not payload.model_name:
            raise BadRequestError(localized("Model name is required"))
        try:
            payload.base_url = await validate_base_url(
                payload.base_url, allow_private=self._allow_private_base_url,
            )
        except UnsafeBaseURLError as e:
            raise BadRequestError(str(e)) from e
        payload.params = _validate_params(payload.params)
        payload.api_key = (payload.api_key or "").strip()

    @staticmethod
    async def _get_owned_personal(
            uow: IUnitOfWork, user_id: str, model_id: str,
    ) -> LLMModel:
        """读取并校验个人模型归属

        Args:
            uow: 工作单元
            user_id: 用户 ID
            model_id: 模型 ID
        """
        model = await uow.llm_model.get(model_id)
        if model is None:
            raise NotFoundError(localized("Model not found"))
        if model.scope is not ModelScope.PERSONAL or model.owner_user_id != user_id:
            raise ForbiddenError(localized("No permission to access this model"))
        return model
