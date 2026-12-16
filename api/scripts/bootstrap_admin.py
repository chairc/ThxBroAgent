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

"""一次性初始化本地超级管理员账号。

适用场景:
- 新库首次部署, OIDC 尚未配置, 需要先创建一个可用密码登录的管理员;
- 已存在同手机号/用户名用户时, 将其提升为 SUPER_ADMIN 并启用。

安全约定:
- 密码至少 8 位; 优先使用环境变量 BOOTSTRAP_ADMIN_PASSWORD 避免出现在 shell 历史/进程列表;
- 默认不覆盖已有密码, 确需重置时显式传 --reset-password;
- 脚本只输出用户 id/用户名/角色, 不输出密码或哈希。

用法(api 容器内, 需先完成 alembic upgrade head):
  docker compose --env-file .env -f docker/docker-compose.yml exec api \\
    python scripts/bootstrap_admin.py --username admin

  # 非交互密码(推荐)
  docker compose ... exec -e BOOTSTRAP_ADMIN_PASSWORD='<强密码>' api \\
    python scripts/bootstrap_admin.py --username admin --phone 13969195503

  # 重置已有管理员密码
  docker compose ... exec -e BOOTSTRAP_ADMIN_PASSWORD='<新密码>' api \\
    python scripts/bootstrap_admin.py --username admin --reset-password

本地直接运行(api 目录, 已配置数据库连接):
  BOOTSTRAP_ADMIN_PASSWORD='<强密码>' python scripts/bootstrap_admin.py --username admin
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.domain.identity.models.user import User, UserRole  # noqa: E402
from app.infrastructure.storage.postgres import get_postgres, get_uow  # noqa: E402

_MIN_PASSWORD_LENGTH = 8
_DEFAULT_USERNAME = "admin"


def _parse_args() -> argparse.Namespace:
    """解析命令行参数

    Returns:
        argparse.Namespace
    """
    parser = argparse.ArgumentParser(description="一次性初始化本地超级管理员账号")
    parser.add_argument(
        "--username", default=_DEFAULT_USERNAME,
        help=f"管理员用户名(默认 {_DEFAULT_USERNAME})",
    )
    parser.add_argument(
        "--phone", default=None,
        help="管理员手机号(默认取 SUPER_ADMIN_PHONE; 传空字符串表示不绑定手机号)",
    )
    parser.add_argument(
        "--display-name", default=None,
        help="显示名称(可选)",
    )
    parser.add_argument(
        "--password", default=None,
        help="管理员密码; 不传则读取环境变量 BOOTSTRAP_ADMIN_PASSWORD",
    )
    parser.add_argument(
        "--reset-password", action="store_true",
        help="已存在管理员时强制重置密码(默认保留已有密码)",
    )
    return parser.parse_args()


async def _bootstrap(args: argparse.Namespace) -> int:
    """创建或提升管理员账号

    Args:
        args: 命令行参数

    Returns:
        进程退出码(0 成功, 1 失败)
    """
    settings = get_settings()
    explicit_phone = args.phone is not None
    phone = args.phone.strip() if explicit_phone else settings.super_admin_phone
    username = (args.username or _DEFAULT_USERNAME).strip()
    password = args.password or os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""

    if not username:
        print("[ERROR] --username 不能为空", file=sys.stderr)
        return 1
    if not password:
        print(
            "[ERROR] 未提供密码: 请传 --password 或设置 BOOTSTRAP_ADMIN_PASSWORD",
            file=sys.stderr,
        )
        return 1
    if len(password) < _MIN_PASSWORD_LENGTH:
        print(f"[ERROR] 密码至少 {_MIN_PASSWORD_LENGTH} 位", file=sys.stderr)
        return 1

    await get_postgres().init()
    try:
        async with get_uow() as uow:
            by_username = await uow.user.get_by_username(username)
            # 显式传 --phone 时按手机号匹配; 否则仅在用户名查不到时兜底按手机号匹配,
            # 避免密码重置等操作把已有账号手机号覆盖成 SUPER_ADMIN_PHONE
            if explicit_phone:
                by_phone = await uow.user.get_by_phone(phone) if phone else None
            elif by_username or not phone:
                by_phone = None
            else:
                by_phone = await uow.user.get_by_phone(phone)

            if by_phone and by_username and by_phone.id != by_username.id:
                print(
                    f"[ERROR] 手机号 {phone} 与用户名 {username} 已属于不同账号, "
                    f"请改用 --username/--phone 指定同一账号",
                    file=sys.stderr,
                )
                return 1

            user = by_username or by_phone
            action = "updated"
            if user is None:
                user = User(
                    username=username,
                    phone=phone,
                    hashed_password=hash_password(password),
                    role=UserRole.SUPER_ADMIN,
                    is_active=True,
                    display_name=args.display_name,
                )
                action = "created"
            else:
                if args.reset_password or not user.hashed_password:
                    user.hashed_password = hash_password(password)
                elif args.password or os.environ.get("BOOTSTRAP_ADMIN_PASSWORD"):
                    print(
                        "[WARN] 账号已存在密码, 本次未覆盖; 如需重置请追加 --reset-password",
                        file=sys.stderr,
                    )
                if not user.username:
                    user.username = username
                # 仅在显式传 --phone 时更新手机号, 避免默认值覆盖已有绑定
                if explicit_phone and phone:
                    user.phone = phone
                if args.display_name:
                    user.display_name = args.display_name
                user.role = UserRole.SUPER_ADMIN
                user.is_active = True

            await uow.user.save(user)

        print(json.dumps({
            "status": "ok",
            "action": action,
            "user_id": user.id,
            "username": user.username,
            "phone": user.phone,
            "role": user.role.value,
            "is_active": user.is_active,
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        await get_postgres().shutdown()


def main() -> None:
    """脚本入口"""
    raise SystemExit(asyncio.run(_bootstrap(_parse_args())))


if __name__ == "__main__":
    main()
