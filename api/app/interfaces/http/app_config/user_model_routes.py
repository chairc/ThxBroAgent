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

"""用户端模型配置路由。

提供聊天可用模型目录与「我的模型」自助管理；所有接口强制当前用户归属，
响应不含密钥明文。
"""
from fastapi import APIRouter, Depends

from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.bootstrap.wiring.models import get_model_catalog_service
from app.domain.app_config.models.llm_model import ModelProbeResult
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.app_config.llm_model import (
    ChatModelItem,
    ChatModelListResponse,
    PersonalLLMModelItem,
    PersonalLLMModelListResponse,
    PersonalLLMModelUpsertRequest,
)
from app.interfaces.schemas.admin.llm_model import LLMModelEnabledRequest, ModelTestRequest
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/app-config", tags=["模型设置"])


@router.get(
    path="/chat-models",
    response_model=Response[ChatModelListResponse],
    summary="获取聊天可用模型",
    description="返回官方模型（含当日配额）与本人模型，以及默认模型 ID",
)
async def list_chat_models(
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[ChatModelListResponse]:
    """读取聊天选择器数据

    Args:
        service: 模型目录服务
        current_user: 当前用户
    """
    catalog = await service.list_available_chat_models(current_user.id)
    return Response.success(data=ChatModelListResponse(
        official=[ChatModelItem.from_entry(entry) for entry in catalog.official],
        personal=[ChatModelItem.from_entry(entry) for entry in catalog.personal],
        default_model_id=catalog.default_model_id,
    ))


@router.get(
    path="/my-models",
    response_model=Response[PersonalLLMModelListResponse],
    summary="获取我的模型列表",
    description="仅返回当前用户自建模型，密钥仅回末4位提示串",
)
async def list_my_models(
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[PersonalLLMModelListResponse]:
    """列出我的模型

    Args:
        service: 模型目录服务
        current_user: 当前用户
    """
    models = await service.list_personal(current_user.id)
    return Response.success(data=PersonalLLMModelListResponse(
        models=[PersonalLLMModelItem.from_domain(model) for model in models],
    ))


@router.post(
    path="/my-models",
    response_model=Response[PersonalLLMModelItem],
    summary="新建我的模型",
    description="新建个人模型；归属强制为当前用户，数量受平台上限约束",
)
async def create_my_model(
        request: PersonalLLMModelUpsertRequest,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[PersonalLLMModelItem]:
    """新建个人模型

    Args:
        request: 模型配置
        service: 模型目录服务
        current_user: 当前用户
    """
    model = await service.create_personal(current_user.id, request.to_domain())
    return Response.success(
        msg="Model created",
        data=PersonalLLMModelItem.from_domain(model),
    )


@router.put(
    path="/my-models/{model_id}",
    response_model=Response[PersonalLLMModelItem],
    summary="更新我的模型",
    description="仅本人模型可更新；api_key 留空表示保持原密钥",
)
async def update_my_model(
        model_id: str,
        request: PersonalLLMModelUpsertRequest,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[PersonalLLMModelItem]:
    """更新个人模型

    Args:
        model_id: 模型 ID
        request: 模型配置
        service: 模型目录服务
        current_user: 当前用户
    """
    model = await service.update_personal(current_user.id, model_id, request.to_domain())
    return Response.success(
        msg="Model updated",
        data=PersonalLLMModelItem.from_domain(model),
    )


@router.delete(
    path="/my-models/{model_id}",
    response_model=Response[None],
    summary="删除我的模型",
    description="仅本人模型可删除",
)
async def delete_my_model(
        model_id: str,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[None]:
    """删除个人模型

    Args:
        model_id: 模型 ID
        service: 模型目录服务
        current_user: 当前用户
    """
    await service.delete_personal(current_user.id, model_id)
    return Response(code=200, msg="Model deleted", data=None)


@router.post(
    path="/my-models/{model_id}/default",
    response_model=Response[None],
    summary="设为我的默认模型",
    description="同用户内默认互斥",
)
async def set_my_default_model(
        model_id: str,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[None]:
    """设为个人默认模型

    Args:
        model_id: 模型 ID
        service: 模型目录服务
        current_user: 当前用户
    """
    await service.set_personal_default(current_user.id, model_id)
    return Response(code=200, msg="Default model updated", data=None)


@router.post(
    path="/my-models/{model_id}/enabled",
    response_model=Response[None],
    summary="启停我的模型",
    description="停用后不出现在聊天选择器",
)
async def set_my_model_enabled(
        model_id: str,
        request: LLMModelEnabledRequest,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[None]:
    """启停个人模型

    Args:
        model_id: 模型 ID
        request: 启停请求
        service: 模型目录服务
        current_user: 当前用户
    """
    await service.set_personal_enabled(current_user.id, model_id, request.enabled)
    return Response(code=200, msg="Model updated", data=None)


@router.post(
    path="/my-models/test",
    response_model=Response[ModelProbeResult],
    summary="测试我的模型连通性",
    description="使用传入配置发起最小探活调用，不写库",
)
async def test_my_model(
        request: ModelTestRequest,
        service: ModelCatalogService = Depends(get_model_catalog_service),
        current_user: User = Depends(get_current_user),
) -> Response[ModelProbeResult]:
    """探活个人模型配置

    Args:
        request: 探活配置
        service: 模型目录服务
        current_user: 当前用户
    """
    result = await service.probe_with_saved_key(
        request.to_domain(), request.model_id, current_user.id,
    )
    return Response.success(data=result)
