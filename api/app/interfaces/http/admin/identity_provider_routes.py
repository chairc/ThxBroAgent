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

"""管理端第三方登录平台配置路由（超管）。"""
import logging

from fastapi import APIRouter, Depends

from app.application.admin.services.identity_provider_admin_service import (
    IdentityProviderAdminService,
)
from app.bootstrap.wiring.admin import get_identity_provider_admin_service
from app.interfaces.schemas import Response
from app.interfaces.schemas.admin.identity_provider import (
    CreateIdentityProviderRequest,
    DeleteIdentityProviderResponse,
    IdentityProviderItem,
    ListIdentityProvidersResponse,
    TestIdentityProviderResponse,
    UpdateIdentityProviderRequest,
)

logger = logging.getLogger(__name__)
admin_router = APIRouter(prefix="/admin/identity-providers", tags=["管理端-第三方登录"])


@admin_router.get(
    path="",
    response_model=Response[ListIdentityProvidersResponse],
    summary="查询第三方登录平台配置",
    description="仅超级管理员可访问；secret 只返回是否已配置，不回显明文",
)
async def list_identity_providers(
    service: IdentityProviderAdminService = Depends(get_identity_provider_admin_service),
) -> Response[ListIdentityProvidersResponse]:
    """查询全部平台配置

    Args:
        service: 平台配置管理服务
    """
    providers = await service.list_providers()
    return Response.success(
        msg="获取第三方登录配置成功",
        data=ListIdentityProvidersResponse(
            providers=[IdentityProviderItem(**item) for item in providers],
            has_secret=any(item["has_secret"] for item in providers),
        ),
    )


@admin_router.post(
    path="",
    response_model=Response[IdentityProviderItem],
    summary="新建第三方登录平台配置",
    description="平台标识必须已有固定适配器；secret 加密落库且不回显",
)
async def create_identity_provider(
    request: CreateIdentityProviderRequest,
    service: IdentityProviderAdminService = Depends(get_identity_provider_admin_service),
) -> Response[IdentityProviderItem]:
    """新建平台配置

    Args:
        request: 创建参数
        service: 平台配置管理服务
    """
    provider = await service.create_provider(request.model_dump())
    return Response.success(msg="创建第三方登录配置成功", data=IdentityProviderItem(**provider))


@admin_router.put(
    path="/{provider_id}",
    response_model=Response[IdentityProviderItem],
    summary="更新第三方登录平台配置",
    description="client_secret 留空表示保持原值；平台标识不可修改",
)
async def update_identity_provider(
    provider_id: str,
    request: UpdateIdentityProviderRequest,
    service: IdentityProviderAdminService = Depends(get_identity_provider_admin_service),
) -> Response[IdentityProviderItem]:
    """更新平台配置

    Args:
        provider_id: 配置主键
        request: 更新参数
        service: 平台配置管理服务
    """
    provider = await service.update_provider(provider_id, request.model_dump())
    return Response.success(msg="更新第三方登录配置成功", data=IdentityProviderItem(**provider))


@admin_router.delete(
    path="/{provider_id}",
    response_model=Response[DeleteIdentityProviderResponse],
    summary="删除第三方登录平台配置",
    description="该平台仍存在用户绑定时返回 409",
)
async def delete_identity_provider(
    provider_id: str,
    service: IdentityProviderAdminService = Depends(get_identity_provider_admin_service),
) -> Response[DeleteIdentityProviderResponse]:
    """删除平台配置

    Args:
        provider_id: 配置主键
        service: 平台配置管理服务
    """
    await service.delete_provider(provider_id)
    return Response.success(
        msg="删除第三方登录配置成功",
        data=DeleteIdentityProviderResponse(deleted=True),
    )


@admin_router.post(
    path="/{provider_id}/test",
    response_model=Response[TestIdentityProviderResponse],
    summary="测试第三方登录平台连通性",
    description="仅探测固定 authorize 端点，不交换令牌、不跟随重定向",
)
async def test_identity_provider(
    provider_id: str,
    service: IdentityProviderAdminService = Depends(get_identity_provider_admin_service),
) -> Response[TestIdentityProviderResponse]:
    """测试平台连通性

    Args:
        provider_id: 配置主键
        service: 平台配置管理服务
    """
    result = await service.test_provider(provider_id)
    return Response.success(
        msg="连通性测试完成", data=TestIdentityProviderResponse(**result),
    )
