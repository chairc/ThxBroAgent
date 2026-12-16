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

"""Skills提示词缓存 - 应用启动时预生成技能索引基础提示词，运行时按需追加会话级上下文

设计:
- 单例模式，应用生命周期内共享一份基础提示词
- 基础提示词包含技能索引和使用原则，启动时由SkillService.generate_skills_prompt生成
- 会话级上下文（最近使用的技能）通过替换</skills_index>标签动态注入
- refresh()方法支持技能目录变更后重新生成
- 跨副本新鲜度(stale-while-revalidate, 2026-10-22 AW轮): 管理端启停/在线编辑
  在任一副本执行后，本副本get_prompt时经仓库stat指纹感知变更并调度异步重建，
  本次调用返回旧值、下一次调用生效——签名保持同步，调用链零传染
"""
import asyncio
import logging
from typing import Optional

from app.domain.skills.services.skill_service import SkillService

logger = logging.getLogger(__name__)


class SkillsPromptCache:
    """Skills提示词缓存单例"""

    _instance: Optional["SkillsPromptCache"] = None
    _base_prompt: str = ""
    _base_prompt_en: str = ""
    _initialized: bool = False
    _skill_service: Optional[SkillService] = None
    _fingerprint: str = ""     # 基础提示词生成时的仓库stat指纹
    _rebuilding: bool = False  # 异步重建防重入标志

    def __new__(cls) -> "SkillsPromptCache":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    async def initialize(cls, skill_service: SkillService) -> None:
        """初始化缓存，生成基础提示词（应用启动时调用）

        Args:
            skill_service: 技能服务
        """
        instance = cls()
        try:
            instance._base_prompt = await skill_service.generate_skills_prompt()
            instance._base_prompt_en = await skill_service.generate_skills_prompt(language="en")
            instance._skill_service = skill_service
            instance._fingerprint = skill_service.stat_fingerprint()
            instance._initialized = True
            logger.info("Skills prompt cache initialized successfully")
        except Exception as e:
            logger.error(f"Skills prompt cache initialization failed: {str(e)}")
            instance._base_prompt = ""
            instance._base_prompt_en = ""
            instance._initialized = False

    @classmethod
    def get_prompt(cls, session_id: Optional[str] = None, language: Optional[str] = None) -> str:
        """获取提示词，可选追加会话级最近使用信息

        Args:
            session_id: 会话 ID
            language: 工作语言；``None``（开关关闭）保持中文原文
        """
        instance = cls()
        english = language not in (None, "zh")
        base_prompt = (instance._base_prompt_en or instance._base_prompt) if english \
            else instance._base_prompt
        if not base_prompt:
            return ""
        cls._maybe_schedule_rebuild(instance)
        if not session_id or not instance._skill_service:
            return base_prompt
        recent = instance._skill_service.get_recent_skills(session_id)
        if not recent:
            return base_prompt
        names = ", ".join(f"`{s}`" for s in recent)
        if not english:
            recent_block = f"\n## 最近使用的Skills\n本对话最近使用: {names}\n"
        else:
            recent_block = f"\n## Recently used Skills\nUsed in this conversation: {names}\n"
        return base_prompt.replace("</skills_index>", f"{recent_block}</skills_index>")

    @classmethod
    def _maybe_schedule_rebuild(cls, instance: "SkillsPromptCache") -> None:
        """stat指纹与生成时不一致时调度异步重建(stale-while-revalidate)

        同步上下文防呆: 指纹读取异常或无运行事件循环时静默跳过，返回旧值;
        防重入标志避免同一变更窗口内重复调度。
        """
        if instance._rebuilding or not instance._skill_service:
            return
        try:
            current = instance._skill_service.stat_fingerprint()
        except Exception:
            return
        if current == instance._fingerprint:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        instance._rebuilding = True
        loop.create_task(cls._rebuild(instance))
        logger.info("Skills prompt cache detected skill changes, async rebuild scheduled")

    @classmethod
    async def _rebuild(cls, instance: "SkillsPromptCache") -> None:
        """异步重建基础提示词(失败保留旧值,下次get_prompt重试)"""
        try:
            await cls.initialize(instance._skill_service)
        except Exception:
            logger.exception("Skills prompt cache async rebuild failed")
        finally:
            instance._rebuilding = False

    @classmethod
    async def refresh(cls, skill_service: SkillService) -> None:
        """刷新缓存（技能目录变更后调用）

        Args:
            skill_service: 技能服务
        """
        await cls.initialize(skill_service)

    @classmethod
    def is_initialized(cls) -> bool:
        """缓存是否已初始化"""
        return cls._instance._initialized if cls._instance else False

    @classmethod
    def reset(cls) -> None:
        """重置缓存（仅用于测试）"""
        if cls._instance:
            instance = cls._instance
            instance._base_prompt = ""
            instance._base_prompt_en = ""
            instance._initialized = False
            instance._skill_service = None
            instance._fingerprint = ""
            instance._rebuilding = False
        cls._instance = None