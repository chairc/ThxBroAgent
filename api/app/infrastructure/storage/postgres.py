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

"""Postgres 客户端单例。

管理异步引擎、会话工厂与 UoW 工厂的初始化与复用。
"""
import logging
from functools import lru_cache
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.domain.ports.storage.uow import IUnitOfWork
from app.infrastructure.persistence.uow import DBUnitOfWork
from app.infrastructure.storage.redis import RedisDeletedSessionAssets
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Postgres:
    """Postgres数据库基础类，用于完成数据库连接等配置操作"""

    def __init__(self):
        """构造函数，完成postgres数据库引擎、会话工厂的创建"""
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker] = None
        self._settings = get_settings()

    async def init(self) -> None:
        """初始化postgres连接"""
        # 1.判断是否已经创建好引擎，如果连上了则中断程序
        if self._engine is not None:
            logger.warning("Postgres engine already initialized, no need to reinitialize")
            return

        try:
            # 2.创建异步引擎
            logger.info("Initializing Postgres connection...")
            self._engine = create_async_engine(
                self._settings.sqlalchemy_database_uri,
                echo=True if self._settings.env == "development" else False,
                pool_pre_ping=True,  # 每次从连接池获取连接前先检测连接是否有效，防止使用已关闭的连接
                # 并发优化: 连接池扩容(默认5+10=15 → 20+40=60),应对高并发场景
                pool_size=20,        # 常驻连接数
                max_overflow=40,     # 突发溢出连接数
                pool_recycle=3600,   # 1小时回收,防止长连接断开
                pool_timeout=30,     # 获取连接超时30s
                # PgBouncer transaction模式兼容性
                # asyncpg默认缓存prepared statements,但PgBouncer transaction模式
                # 在事务间复用后端连接,导致prepared statement引用失效。
                # 禁用asyncpg内部缓存(statement_cache_size=0)即可兼容,性能影响极小
                # (SQLAlchemy自身有查询缓存,不依赖asyncpg的prepared statement缓存)
                connect_args={
                    "statement_cache_size": 0,
                },
            )

            # 3.创建会话工厂
            self._session_factory = async_sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=self._engine,
            )
            logger.info("Postgres session factory created")

            # 4.连接Postgres并执行预操作
            async with self._engine.begin() as async_conn:
                # 5.检查是否安装了uuid扩展，如果没有的话则安装
                await async_conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";'))
                logger.info("Connected to Postgres and installed uuid-ossp extension")
        except Exception as e:
            logger.error(f"Failed to connect to Postgres: {str(e)}")
            raise

    async def shutdown(self) -> None:
        """关闭Postgres连接"""
        if self._engine:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
            logger.info("Postgres connection closed")

        # 2.清除缓存
        get_postgres.cache_clear()

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """只读属性，返回已初始化的会话工厂"""
        if self._session_factory is None:
            raise RuntimeError("Postgres未初始化，请先调用init()函数初始化")
        return self._session_factory

    def pool_status(self) -> Optional[str]:
        """连接池水位状态字符串(供可观测性采集,未初始化返回None)"""
        if self._engine is None:
            return None
        return self._engine.pool.status()


@lru_cache()
def get_postgres() -> Postgres:
    """获取Postgres实例"""
    return Postgres()


async def get_db_session() -> AsyncSession:
    """FastAPI依赖项，用于在每个请求中异步获取数据库会话实例，确保会话在正确使用后被关闭"""
    # 1.获取引擎和会话工厂
    db = get_postgres()
    session_factory = db.session_factory

    # 2.创建会话上下文，在上下文内完成数据提交
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_session_factory():
    """获取数据库会话工厂"""
    db = get_postgres()
    return db.session_factory


def get_uow() -> IUnitOfWork:
    """获取uow
    """
    return DBUnitOfWork(session_factory=get_session_factory(), deleted_assets=RedisDeletedSessionAssets())