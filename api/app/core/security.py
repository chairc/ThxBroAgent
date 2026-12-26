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

"""JWT令牌生成/验证 + 密码哈希 + Token黑名单 + 用户身份校验

认证体系以SSO单点登录为主,同时支持管理员初始化密码后的手机号+密码登录。
"""
import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import get_settings
from app.domain.ports.runtime.providers import get_redis
from app.core.i18n import localized

logger = logging.getLogger(__name__)

security = HTTPBearer()

_ACCESS_TOKEN_TYPE = "access"
_REFRESH_TOKEN_TYPE = "refresh"

# 密码哈希参数(PBKDF2-HMAC-SHA256, 使用标准库避免引入额外依赖)
_PASSWORD_ALGORITHM = "pbkdf2_sha256"
_PASSWORD_ITERATIONS = 600_000
_PASSWORD_SALT_BYTES = 16
_PASSWORD_HASH_BYTES = 32


def hash_password(password: str) -> str:
    """生成密码哈希

    Args:
        password: 明文密码

    Returns:
        str: 形如 algorithm$iterations$salt$hash 的哈希串，salt/hash 为 Base64
    """
    salt = secrets.token_bytes(_PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt,
        _PASSWORD_ITERATIONS, dklen=_PASSWORD_HASH_BYTES,
    )
    return (
        f"{_PASSWORD_ALGORITHM}${_PASSWORD_ITERATIONS}"
        f"${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"
    )


def verify_password(password: str, hashed_password: str) -> bool:
    """校验明文密码与哈希是否匹配

    Args:
        password: 明文密码
        hashed_password: 已存储的密码哈希

    Returns:
        bool: 匹配返回 True；未设置密码或格式非法返回 False
    """
    if not hashed_password:
        return False
    try:
        algorithm, iterations, salt_b64, digest_b64 = hashed_password.split("$", 3)
        if algorithm != _PASSWORD_ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations), dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """创建 JWT 访问令牌

    Args:
        data: 写入 payload 的声明
        expires_delta: 自定义有效期；默认取配置 access_token_expire_minutes

    Returns:
        str: 编码后的 JWT
    """
    settings = get_settings()
    to_encode = data.copy()
    to_encode["type"] = _ACCESS_TOKEN_TYPE
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def create_refresh_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """创建 JWT 刷新令牌

    Args:
        data: 写入 payload 的声明
        expires_delta: 自定义有效期；默认取配置 refresh_token_expire_hours

    Returns:
        str: 编码后的 JWT
    """
    settings = get_settings()
    to_encode = data.copy()
    to_encode["type"] = _REFRESH_TOKEN_TYPE
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=settings.refresh_token_expire_hours))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def create_token_pair(user_id: str, auth_version: int = 0) -> Tuple[str, str]:
    """创建访问令牌与刷新令牌

    Args:
        user_id: 用户 ID，写入 sub 声明
        auth_version: 用户认证版本，写入 ver 声明；旧令牌缺省视为 0

    Returns:
        tuple[str, str]: (access_token, refresh_token)
    """
    token_data = {"sub": user_id, "ver": auth_version}
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)
    return access_token, refresh_token


def decode_token(token: str) -> dict:
    """解码并校验 JWT

    Args:
        token: JWT 字符串

    Returns:
        dict: 解码后的 payload

    Raises:
        HTTPException: 令牌无效或过期时抛出 401。
    """
    settings = get_settings()
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except JWTError:
        raise credentials_exception


def _validate_token_payload(token: str, expected_type: str) -> dict:
    """校验令牌类型并返回完整 payload, 类型不匹配或令牌无效则抛出401"""
    payload = decode_token(token)
    token_type = payload.get("type")
    if token_type != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=localized("Invalid token type, a {expected_type} token is required", expected_type=expected_type),
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("sub") is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The token is missing the user identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def _validate_token_type(token: str, expected_type: str) -> str:
    """校验令牌类型并返回用户ID, 类型不匹配或令牌无效则抛出401"""
    return str(_validate_token_payload(token, expected_type)["sub"])


def token_auth_version(payload: dict) -> int:
    """读取令牌中的认证版本声明, 旧令牌缺省为 0

    Args:
        payload: 解码后的 JWT payload
    """
    try:
        return int(payload.get("ver", 0))
    except (TypeError, ValueError):
        return 0


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    """从 Bearer 凭据中解析当前用户 ID，并校验黑名单

    Args:
        credentials: FastAPI 注入的 Bearer 凭据

    Returns:
        str: 当前用户 ID

    Raises:
        HTTPException: 令牌无效、类型错误或已登出时抛出 401。
    """
    user_id = _validate_token_type(credentials.credentials, _ACCESS_TOKEN_TYPE)
    # 检查令牌是否已被登出加入黑名单
    if await is_token_blacklisted(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The token is no longer valid, please sign in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


# 可选认证：无凭据时返回 None，用于同一接口同时服务匿名与已登录调用方
optional_security = HTTPBearer(auto_error=False)


async def get_optional_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
) -> Optional[str]:
    """可选解析当前用户 ID

    未携带凭据时返回 None；携带有效 access_token 时返回用户 ID；
    无效/过期/已登出令牌按 401 处理，避免把坏令牌当成匿名请求。

    Args:
        credentials: 可选 Bearer 凭据

    Returns:
        Optional[str]: 当前用户 ID；未携带凭据时为 None

    Raises:
        HTTPException: 令牌无效、类型错误或已登出时抛出 401。
    """
    if credentials is None:
        return None
    user_id = _validate_token_type(credentials.credentials, _ACCESS_TOKEN_TYPE)
    if await is_token_blacklisted(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The token is no longer valid, please sign in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


def _get_token_blacklist() -> Optional["TokenBlacklist"]:
    """获取Token黑名单实例(用于认证校验), Redis不可用时返回None(降级fail-open并记录告警)"""
    try:
        redis_client = get_redis()
        return TokenBlacklist(redis_client=redis_client.client)
    except Exception as e:
        # Redis不可用时降级fail-open: 已登出令牌仍可使用直到自然过期。
        # 记录告警以便运维感知Redis故障,避免静默跳过黑名单校验。
        logger.warning(f"Redis unavailable, Token blacklist check skipped (fail-open): {e}")
        return None


_blacklist_failure_logged = False


async def is_token_blacklisted(token: str) -> bool:
    """查询令牌是否已登出（Redis 运行期异常按未命中降级）

    Redis 未初始化或运行期断连时 fail-open：已登出令牌在自然过期前仍可用，
    与 `_get_token_blacklist` 的既有降级语义一致，避免缓存故障放大为全站 401/500。

    Args:
        token: JWT 字符串

    Returns:
        bool: 在黑名单中返回 True；未初始化或查询异常返回 False
    """
    global _blacklist_failure_logged
    blacklist = _get_token_blacklist()
    if blacklist is None:
        return False
    try:
        return await blacklist.is_blacklisted(token)
    except Exception as e:
        # 同一进程只告警一次，避免 Redis 断连时按请求刷屏
        if not _blacklist_failure_logged:
            _blacklist_failure_logged = True
            logger.warning(
                "Token blacklist lookup failed, skipping check (fail-open): %s", e,
            )
        return False


class TokenBlacklist:
    """基于Redis的Token黑名单, 用于登出时使令牌失效"""

    KEY_PREFIX = "token_blacklist:"

    def __init__(self, redis_client) -> None:
        self._redis = redis_client

    async def add(self, token: str, expire_seconds: int) -> None:
        """将令牌加入黑名单

        Args:
            token: JWT 字符串
            expire_seconds: 令牌剩余有效秒数，作为 Redis TTL

        Returns:
            None
        """
        key = f"{self.KEY_PREFIX}{token}"
        await self._redis.set(key, "1", ex=expire_seconds)

    async def is_blacklisted(self, token: str) -> bool:
        """判断令牌是否在黑名单中

        Args:
            token: JWT 字符串

        Returns:
            bool: 在黑名单中返回 True
        """
        key = f"{self.KEY_PREFIX}{token}"
        return await self._redis.exists(key) > 0

    @staticmethod
    def get_remaining_seconds(payload: dict) -> int:
        """计算 JWT 剩余有效秒数

        Args:
            payload: 解码后的 JWT payload，含 exp

        Returns:
            int: 剩余秒数，最小为 0
        """
        exp = payload.get("exp", 0)
        remaining = exp - int(datetime.now(timezone.utc).timestamp())
        return max(remaining, 0)
