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

"""第三方登录平台配置管理服务（超管）。

负责平台配置的查询、创建、更新、删除与连通性测试；secret 只写不读，
加解密由仓储层完成，任何返回值都不包含明文。
"""
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.application.errors.exceptions import BadRequestError, ConflictError, NotFoundError
from app.domain.identity.models.third_party import IdentityProvider
from app.domain.ports.identity.third_party import ThirdPartyAuthProvider
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

_ALLOWED_CODE_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789_-")


class IdentityProviderAdminService:
    """第三方登录平台配置管理服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            provider_resolver: Callable[[str], Optional[ThirdPartyAuthProvider]],
            supported_codes: Callable[[], List[str]],
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            provider_resolver: 平台适配器解析函数
            supported_codes: 已注册适配器的平台标识列表
        """
        self._uow_factory = uow_factory
        self._provider_resolver = provider_resolver
        self._supported_codes = supported_codes

    async def list_providers(self) -> List[Dict[str, Any]]:
        """查询全部平台配置（含禁用），secret 仅返回是否已配置"""
        async with self._uow_factory() as uow:
            providers = await uow.identity_provider.get_all()
        return [self._to_view(p) for p in providers]

    async def create_provider(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """新建平台配置

        Args:
            payload: 创建参数

        Raises:
            BadRequestError: 平台标识不支持、必填缺失或 secret 为空
            ConflictError: 平台标识已存在
        """
        code = self._normalize_code(payload.get("code"))
        display_name = str(payload.get("display_name") or "").strip()
        client_id = str(payload.get("client_id") or "").strip()
        client_secret = str(payload.get("client_secret") or "").strip()
        if not display_name or not client_id or not client_secret:
            raise BadRequestError("Display name, ClientID and ClientSecret are required")

        provider = IdentityProvider(
            code=code,
            display_name=display_name,
            enabled=bool(payload.get("enabled", False)),
            sort_order=self._normalize_sort_order(payload.get("sort_order")),
            icon_url=self._normalize_icon(payload.get("icon_url")),
            client_id=client_id,
            client_secret=client_secret,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        async with self._uow_factory() as uow:
            if await uow.identity_provider.get_by_code(code):
                raise ConflictError("This identity provider already exists")
            await uow.identity_provider.save(provider)
        logger.info("identity provider created: code=%s", code)
        return self._to_view(provider)

    async def update_provider(self, provider_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """更新平台配置；secret 为空表示保持原值

        Args:
            provider_id: 配置主键
            payload: 更新参数

        Raises:
            NotFoundError: 配置不存在
            BadRequestError: 必填字段为空
        """
        async with self._uow_factory() as uow:
            provider = await uow.identity_provider.get_by_id(provider_id)
            if not provider:
                raise NotFoundError("Identity provider not found")

            display_name = str(payload.get("display_name") or "").strip()
            client_id = str(payload.get("client_id") or "").strip()
            if not display_name or not client_id:
                raise BadRequestError("Display name and ClientID are required")

            provider.display_name = display_name
            provider.client_id = client_id
            if "enabled" in payload:
                provider.enabled = bool(payload.get("enabled"))
            if "sort_order" in payload:
                provider.sort_order = self._normalize_sort_order(payload.get("sort_order"))
            if "icon_url" in payload:
                provider.icon_url = self._normalize_icon(payload.get("icon_url"))
            new_secret = str(payload.get("client_secret") or "").strip()
            # 空 secret 保持原密文：显式置空让仓储跳过重写
            provider.client_secret = new_secret or None
            provider.updated_at = datetime.now()
            await uow.identity_provider.save(provider)

            stored = await uow.identity_provider.get_by_id(provider_id)
        logger.info("identity provider updated: code=%s secret_changed=%s", provider.code, bool(new_secret))
        return self._to_view(stored or provider)

    async def delete_provider(self, provider_id: str) -> None:
        """删除平台配置；存在绑定时拒绝

        Args:
            provider_id: 配置主键

        Raises:
            NotFoundError: 配置不存在
            ConflictError: 该平台仍存在用户绑定
        """
        async with self._uow_factory() as uow:
            provider = await uow.identity_provider.get_by_id(provider_id)
            if not provider:
                raise NotFoundError("Identity provider not found")
            if await uow.user_identity.count_by_provider(provider.code) > 0:
                raise ConflictError("This identity provider still has linked users")
            await uow.identity_provider.delete(provider_id)
        logger.info("identity provider deleted: code=%s", provider.code)

    async def test_provider(self, provider_id: str) -> Dict[str, Any]:
        """探测平台授权端点可达性（不交换令牌、不跟随重定向）

        Args:
            provider_id: 配置主键

        Raises:
            NotFoundError: 配置不存在或平台不受支持
        """
        async with self._uow_factory() as uow:
            provider = await uow.identity_provider.get_by_id(provider_id)
        if not provider:
            raise NotFoundError("Identity provider not found")
        adapter = self._provider_resolver(provider.code)
        if adapter is None:
            raise NotFoundError("Identity provider is not supported")
        try:
            latency_ms = await adapter.probe(provider)
        except ValueError:
            return {"reachable": False, "latency_ms": None, "message": "Endpoint unreachable"}
        return {"reachable": True, "latency_ms": latency_ms, "message": "OK"}

    def _normalize_code(self, raw: Any) -> str:
        """校验并归一化平台标识

        Args:
            raw: 原始平台标识

        Raises:
            BadRequestError: 标识为空、含非法字符或没有对应适配器
        """
        code = str(raw or "").strip().lower()
        if not code or any(ch not in _ALLOWED_CODE_CHARS for ch in code):
            raise BadRequestError("Invalid identity provider code")
        if code not in self._supported_codes():
            raise BadRequestError("This identity provider is not supported")
        return code

    @staticmethod
    def _normalize_sort_order(raw: Any) -> int:
        """归一化排序值，非法值按 0 处理

        Args:
            raw: 原始排序值
        """
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _normalize_icon(raw: Any) -> Optional[str]:
        """归一化图标地址，空值返回 None

        Args:
            raw: 原始图标地址
        """
        value = str(raw or "").strip()
        return value[:512] if value else None

    @staticmethod
    def _to_view(provider: IdentityProvider) -> Dict[str, Any]:
        """转换为管理端视图（不含 secret 明文）

        Args:
            provider: 平台配置
        """
        return {
            "id": provider.id,
            "code": provider.code,
            "display_name": provider.display_name,
            "enabled": provider.enabled,
            "sort_order": provider.sort_order,
            "icon_url": provider.icon_url,
            "client_id": provider.client_id,
            "has_secret": bool(provider.client_secret),
            "created_at": provider.created_at.isoformat() if provider.created_at else None,
            "updated_at": provider.updated_at.isoformat() if provider.updated_at else None,
        }
