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

"""一次性加密存量自建凭证(D6)

范围:
- mcp_servers.headers
- a2a_servers.auth_config
- user_mcp_api_keys.api_key(管理员为平台 MCP 分发的用户个人密钥)
(入站 a2a_inbound_clients 已是哈希存储, 不在本脚本范围)

特性:
- 幂等: 已加密且 key_id 与当前密钥一致的值保持不变
- 读兼容: 无 `enc:v1:` 前缀的历史明文直接加密
- 轮换: `--old-key` 用旧 Fernet 密钥解密, 再用当前密钥重新加密
- 默认 dry-run 只统计, 显式 `--apply` 才写库; 每批提交, 失败行不影响其他行

用法(api 目录):
  # 1) 预览存量
  python scripts/encrypt_credentials.py --dry-run
  # 2) 加密存量
  python scripts/encrypt_credentials.py --apply
  # 3) 密钥轮换(先用旧密钥解密, 再用新密钥加密)
  python scripts/encrypt_credentials.py --apply --old-key "<OLD_FERNET_KEY>"

密钥丢失后果:
  密文不可逆。丢失 CREDENTIAL_ENCRYPTION_KEY 后, 已加密凭证无法恢复,
  只能由用户/管理员重新录入(用户自建 MCP/A2A 需重新填写请求头或 auth_config)。
  因此密钥必须与数据库备份**分开**保存, 至少保留上一把旧密钥直到轮换完成。
"""
import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.infrastructure.persistence.a2a.models.a2a_server import A2AServerModel
from app.infrastructure.persistence.app_config.models.mcp_server import MCPServerModel
from app.infrastructure.persistence.admin.models.permission import UserMcpApiKeyModel
from app.infrastructure.security.credential_cipher import (  # noqa: E402
    CIPHERTEXT_PREFIX,
    CredentialDecryptionError,
    FernetCredentialCipher,
    decrypt_secret_payload,
    encrypt_secret_payload,
    get_credential_cipher,
)
from app.infrastructure.storage.postgres import get_postgres, get_session_factory  # noqa: E402


def _contains_plaintext(value: Any) -> bool:
    """是否存在未加密的字符串叶子节点"""
    if isinstance(value, str):
        return bool(value) and not value.startswith(CIPHERTEXT_PREFIX)
    if isinstance(value, dict):
        return any(_contains_plaintext(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_plaintext(v) for v in value)
    return False


def _transform(value: Any, decrypt_fn, encrypt_fn) -> Any:
    """递归先解密(读兼容明文)再加密"""
    if isinstance(value, str):
        return encrypt_fn(decrypt_fn(value))
    if isinstance(value, dict):
        return {k: _transform(v, decrypt_fn, encrypt_fn) for k, v in value.items()}
    if isinstance(value, list):
        return [_transform(v, decrypt_fn, encrypt_fn) for v in value]
    return value


async def _process_table(session, model, column: str, label: str, args) -> Tuple[int, int, int]:
    """处理单表: 返回 (扫描行数, 需变更行数, 失败行数)"""
    current = get_credential_cipher()
    old_cipher = FernetCredentialCipher(args.old_key.encode("ascii")) if args.old_key else None

    def decrypt_fn(v: str) -> str:
        if old_cipher is not None and isinstance(v, str) and v.startswith(CIPHERTEXT_PREFIX):
            return old_cipher.decrypt(v)
        return decrypt_secret_payload(v)

    def encrypt_fn(v: str) -> str:
        return current.encrypt(v)

    rows = (await session.execute(select(model))).scalars().all()
    scanned = len(rows)
    changed = 0
    failed = 0
    for row in rows:
        payload = getattr(row, column)
        if not payload:
            continue
        needs_change = bool(args.old_key) or _contains_plaintext(payload)
        if not needs_change:
            continue
        changed += 1
        if args.dry_run:
            continue
        try:
            setattr(row, column, _transform(payload, decrypt_fn, encrypt_fn))
        except (CredentialDecryptionError, ValueError) as e:
            failed += 1
            changed -= 1
            identity = getattr(row, "id", None) or (
                f"{getattr(row, 'user_id', '')}/{getattr(row, 'mcp_server_name', '')}"
            )
            print(f"[FAIL] {label} id={identity}: {e}", file=sys.stderr)
    if not args.dry_run:
        await session.commit()
    return scanned, changed, failed


async def run(args) -> int:
    await get_postgres().init()
    session_factory = get_session_factory()
    report: Dict[str, Any] = {
        "generated_at": datetime.now().isoformat(),
        "dry_run": bool(args.dry_run),
        "old_key_rotation": bool(args.old_key),
        "tables": {},
    }
    total_failed = 0
    async with session_factory() as session:
        for model, column, label in (
            (MCPServerModel, "headers", "mcp_servers.headers"),
            (A2AServerModel, "auth_config", "a2a_servers.auth_config"),
            (UserMcpApiKeyModel, "api_key", "user_mcp_api_keys.api_key"),
        ):
            scanned, changed, failed = await _process_table(session, model, column, label, args)
            report["tables"][label] = {
                "scanned": scanned, "changed": changed, "failed": failed,
            }
            total_failed += failed
    import json
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if total_failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="一次性加密存量自建凭证(MCP headers / A2A auth_config)")
    parser.add_argument("--apply", action="store_true", help="真正写库(默认 dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库(默认行为)")
    parser.add_argument("--old-key", default="", help="旧 Fernet 密钥(轮换时用于解密存量密文)")
    args = parser.parse_args()
    args.dry_run = not args.apply
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
