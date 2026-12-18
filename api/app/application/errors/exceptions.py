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

"""应用层异常定义

定义应用层业务异常的基类、错误码与用户可见文案，供接口层映射为统一响应体。
`NotFoundError` / `ValidationError` / `ServerRequestsError` 为跨层共享异常，
定义在 `app.domain.errors`，在此再导出以保持应用层异常入口统一。
"""
from typing import Any, List, Optional

from app.domain.app_config.models.llm_model import ModelScope
from app.domain.errors import ConflictError, NotFoundError, ServerRequestsError, ValidationError

__all__ = [
    "AppException",
    "BadRequestError",
    "NotFoundError",
    "ForbiddenError",
    "ConflictError",
    "BotUnavailableError",
    "ValidationError",
    "AssetDeletionBlockedError",
    "TooManyRequestsError",
    "PayloadTooLargeError",
    "QuotaExceededError",
    "ModelNotConfiguredError",
    "ModelNotAccessibleError",
    "ModelQuotaExceededError",
    "CreditsExhaustedError",
    "CreditsUnavailableError",
    "ServiceUnavailableError",
    "ServerRequestsError",
]


class AppException(RuntimeError):
    """基础应用异常类，继承RuntimeError"""

    def __init__(
            self,
            code: int = 400,  # 自定义业务错误码
            status_code: int = 400,
            msg: str = "应用发生错误请稍后尝试",
            data: Any = None,
    ):
        """构造函数，完成错误数据初始化"""
        self.code = code
        self.status_code = status_code
        self.msg = msg
        self.data = data
        super().__init__()


class BadRequestError(AppException):
    """客户端请求错误"""

    def __init__(self, msg: str = "客户端请求错误，请检查后重试"):
        super().__init__(status_code=400, code=400, msg=msg)


class ForbiddenError(AppException):
    """权限不足错误(已登录但无权访问该资源)"""

    def __init__(self, msg: str = "无权访问该资源"):
        super().__init__(status_code=403, code=403, msg=msg)


class BotUnavailableError(AppException):
    """Bot 不可用（执行期显式拒绝，不做静默降级）

    reason 用于机器可读的原因分类：
    bot_missing / bot_disabled / version_revoked / permission_revoked / config_invalid
    """

    def __init__(self, msg: str, reason: str = "bot_unavailable"):
        self.reason = reason
        super().__init__(status_code=409, code=409, msg=msg)


class AssetDeletionBlockedError(AppException):
    """删除用户资产预检阻断(409)

    全局异常处理器只回传 code/msg, 不转发 data; 路由捕获本异常后
    自行组装统一 Response, 把 impact/remediation 放入 data 返回。
    """

    def __init__(
            self,
            msg: str,
            impact: Any = None,
            remediation: Optional[List[str]] = None,
    ):
        self.impact = impact
        self.remediation = list(remediation or [])
        super().__init__(status_code=409, code=409, msg=msg)


class TooManyRequestsError(AppException):
    """请求过多错误（触发限流）"""

    def __init__(self, msg: str = "请求过多，触发限流，请稍后重试"):
        super().__init__(status_code=429, code=429, msg=msg)


class PayloadTooLargeError(AppException):
    """上传内容超过大小上限错误(413)"""

    def __init__(self, msg: str = "The uploaded file is too large"):
        super().__init__(status_code=413, code=413, msg=msg)


class QuotaExceededError(AppException):
    """云空间配额不足错误(409)"""

    def __init__(self, msg: str = "Storage quota exceeded"):
        super().__init__(status_code=409, code=409, msg=msg)


class ModelNotConfiguredError(AppException):
    """无任何可用模型（业务码 46001，提示去设置-自定义模型配置）"""

    def __init__(self, msg: str):
        super().__init__(status_code=400, code=46001, msg=msg)


class ModelNotAccessibleError(AppException):
    """指定模型不可用（越权/已停用/不健康，业务码 46003）"""

    def __init__(self, msg: str, model_id: Optional[str] = None):
        self.model_id = model_id
        super().__init__(status_code=403, code=46003, msg=msg)


class ModelQuotaExceededError(AppException):
    """官方模型每日配额耗尽（业务码 46002，不做隐式降级）

    model_id / scope 供审计记录使用；前端按 `46002` 展示配额提示。
    """

    def __init__(
            self,
            msg: str,
            model_id: Optional[str] = None,
            model_name: Optional[str] = None,
            scope: ModelScope = ModelScope.OFFICIAL,
    ):
        self.model_id = model_id
        self.model_name = model_name or model_id or ""
        self.scope = scope
        super().__init__(status_code=429, code=46002, msg=msg)


class CreditsExhaustedError(AppException):
    """积分额度已耗尽（业务码 49002，阻断对话）

    套餐额度与积分均已用尽，对话前拒绝；前端展示友好提示并引导升级/充值。
    """

    def __init__(self, msg: str = "Your plan and credit quota have been used up"):
        super().__init__(status_code=429, code=49002, msg=msg)


class CreditsUnavailableError(AppException):
    """无可用积分额度（业务码 49003，阻断对话）

    用户无个人套餐、无积分、无组织套餐，直接禁止对话。
    """

    def __init__(self, msg: str = "No credit quota is available"):
        super().__init__(status_code=403, code=49003, msg=msg)


class ServiceUnavailableError(AppException):
    """依赖服务不可用错误(如 OIDC IdP / Redis 不可达)"""

    def __init__(self, msg: str = "服务暂不可用，请稍后重试"):
        super().__init__(status_code=503, code=503, msg=msg)
