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

"""用户自建 MCP/A2A 凭证的落库加密(D6)

设计:
- 落库统一加密, 读取兼容历史明文: 密文格式 `enc:v1:<key_id>:<fernet_token>`,
  无前缀的值按历史明文原样返回, 因此可以灰度迁移(database 里新旧共存)。
- 加解密边界放在仓储层(save/_to_config), 业务层拿到的始终是明文,
  运行时注入、健康检查、模型调用不需要感知加密。
- 预留 KMS 接口: `register_cipher_provider(name, factory)` 可注册外部 KMS 实现,
  通过 `CREDENTIAL_ENCRYPTION_PROVIDER` 切换; 默认 `local` 使用本地 Fernet 密钥。
- 密钥来源: `CREDENTIAL_ENCRYPTION_KEY`(Fernet key); 未配置时从 `SECRET_KEY`
  派生, 保证已有部署升级后无需额外配置即可加密, 同时支持显式覆盖。

密钥丢失的后果与备份要求见 docs/capability-governance-model-2026-11.md §11.7:
密文不可逆, 丢失密钥等于所有已加密凭证失效(需重新录入), 因此密钥必须与数据库备份分开、长期保存。
"""
import base64
import hashlib
import threading
from typing import Any, Callable, Dict, Optional, Protocol

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

CIPHERTEXT_PREFIX = "enc:v1:"
_KEY_DERIVATION_SALT = "skillhub:credential:v1:"


class CredentialDecryptionError(RuntimeError):
    """凭证解密失败(密钥不匹配或密文损坏)"""


class CredentialCipher(Protocol):
    """凭证加解密接口(KMS 实现需满足此协议)"""

    key_id: str

    def encrypt(self, value: str) -> str:
        """加密明文字符串

        Args:
            value: 取值
        """
        ...

    def decrypt(self, value: str) -> str:
        """解密密文字符串

        Args:
            value: 取值
        """
        ...


class FernetCredentialCipher:
    """本地 Fernet 实现: AES-128-CBC + HMAC-SHA256"""

    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)
        self.key_id = hashlib.sha256(key).hexdigest()[:12]

    def encrypt(self, value: str) -> str:
        """加密明文字符串

        Args:
            value: 取值
        """
        if not value or is_encrypted(value):
            return value
        token = self._fernet.encrypt(value.encode("utf-8")).decode("ascii")
        return f"{CIPHERTEXT_PREFIX}{self.key_id}:{token}"

    def decrypt(self, value: str) -> str:
        """解密密文字符串

        Args:
            value: 取值
        """
        if not value or not is_encrypted(value):
            # 读兼容: 历史明文直接返回
            return value
        try:
            _, _, key_id, token = value.split(":", 3)
        except ValueError as e:
            raise CredentialDecryptionError("凭证密文格式非法") from e
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as e:
            raise CredentialDecryptionError(
                f"凭证解密失败: 当前密钥(key_id={self.key_id})与密文(key_id={key_id})不匹配，"
                "请检查 CREDENTIAL_ENCRYPTION_KEY 是否正确，或使用轮换脚本以旧密钥解密后重加密"
            ) from e


_PROVIDERS: Dict[str, Callable[[], CredentialCipher]] = {}
_cipher_lock = threading.Lock()
_cached_cipher: Optional[CredentialCipher] = None
_cached_signature: Optional[str] = None


def register_cipher_provider(name: str, factory: Callable[[], CredentialCipher]) -> None:
    """注册外部 KMS 提供方(预留接口)

    示例: register_cipher_provider("kms", lambda: MyKmsCipher(...))
    之后设置 CREDENTIAL_ENCRYPTION_PROVIDER=kms 即可切换。

    Args:
        name: 名称
        factory: 工厂对象
    """
    _PROVIDERS[name] = factory


def reset_credential_cipher_cache() -> None:
    """清空缓存(切换密钥/测试用)"""
    global _cached_cipher, _cached_signature
    with _cipher_lock:
        _cached_cipher = None
        _cached_signature = None


def set_credential_cipher(cipher: Optional[CredentialCipher]) -> None:
    """显式注入加解密实现(测试或自定义 KMS 装配)

    Args:
        cipher: 加密器
    """
    global _cached_cipher, _cached_signature
    with _cipher_lock:
        _cached_cipher = cipher
        _cached_signature = "injected"


def _derive_key(secret_key: str) -> bytes:
    digest = hashlib.sha256((_KEY_DERIVATION_SALT + secret_key).encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _build_local_cipher(key_setting: str) -> CredentialCipher:
    raw = (key_setting or "").strip()
    if raw:
        try:
            return FernetCredentialCipher(raw.encode("ascii"))
        except Exception as e:
            raise ValueError(
                "CREDENTIAL_ENCRYPTION_KEY 不是合法的 Fernet 密钥"
                "(应为 urlsafe base64 的 32 字节，可用 "
                "`python -c \"from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())\"` 生成)"
            ) from e
    return FernetCredentialCipher(_derive_key(get_settings().secret_key))


def get_credential_cipher() -> CredentialCipher:
    """获取当前生效的加解密实现(按 provider + key 缓存)"""
    global _cached_cipher, _cached_signature
    settings = get_settings()
    provider = (settings.credential_encryption_provider or "local").strip().lower()
    signature = f"{provider}:{settings.credential_encryption_key}"
    with _cipher_lock:
        if _cached_cipher is not None and _cached_signature == signature:
            return _cached_cipher
        if provider != "local":
            factory = _PROVIDERS.get(provider)
            if factory is None:
                raise ValueError(f"未注册的凭证加密提供方: {provider}")
            cipher = factory()
        else:
            cipher = _build_local_cipher(settings.credential_encryption_key)
        _cached_cipher = cipher
        _cached_signature = signature
        return cipher


def is_encrypted(value: Any) -> bool:
    """判断是否加密

    Args:
        value: 取值
    """
    return isinstance(value, str) and value.startswith(CIPHERTEXT_PREFIX)


def encrypt_secret_value(value: Any) -> Any:
    """加密密钥 value

    Args:
        value: 取值
    """
    if isinstance(value, str):
        return get_credential_cipher().encrypt(value)
    return value


def decrypt_secret_value(value: Any) -> Any:
    """解密密钥 value

    Args:
        value: 取值
    """
    if isinstance(value, str):
        return get_credential_cipher().decrypt(value)
    return value


def encrypt_secret_payload(value: Any) -> Any:
    """递归加密 JSONB 凭证(payload 为 dict/list/str)

    Args:
        value: 取值
    """
    if isinstance(value, str):
        return encrypt_secret_value(value)
    if isinstance(value, dict):
        return {k: encrypt_secret_payload(v) for k, v in value.items()}
    if isinstance(value, list):
        return [encrypt_secret_payload(v) for v in value]
    return value


def decrypt_secret_payload(value: Any) -> Any:
    """递归解密 JSONB 凭证, 无前缀的历史明文原样返回

    Args:
        value: 取值
    """
    if isinstance(value, str):
        return decrypt_secret_value(value)
    if isinstance(value, dict):
        return {k: decrypt_secret_payload(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decrypt_secret_payload(v) for v in value]
    return value