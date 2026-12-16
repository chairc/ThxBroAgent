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

"""Skills领域服务 - 技能查询、匹配与提示词生成的核心业务逻辑

架构设计(借鉴OpenClaw AgentSkills规范):
- 声明式元数据: 技能通过SKILL.md frontmatter声明file_extensions/enabled/keywords
- 动态扩展: 新增技能只需创建目录+SKILL.md，无需修改服务代码
- 集中过滤: _get_visible_skills统一过滤enabled=False的技能
- 分层注入: 附件驱动时注入摘要+指南，通过truncate_guide_for_injection控制上下文膨胀
"""
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple, TYPE_CHECKING

from app.domain.skills.models.skill import Skill
from app.domain.skills.repositories.skill_repository import ISkillRepository

if TYPE_CHECKING:
    from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache

logger = logging.getLogger(__name__)

_MAX_GUIDE_LENGTH = 16000       # get_skill_guide返回内容的最大长度
_MAX_INJECTION_LENGTH = 32000   # 上下文注入指南的最大长度
_GUIDE_L1_TTL_SECONDS = 60      # L1内存指南缓存TTL: 多副本场景下跨副本陈旧收敛窗口
_SKILL_GUIDE_GLOBAL_SESSION = "__global__"  # 技能指南为全局共享(非会话级),使用固定session_id


@dataclass
class SkillMatch:
    """技能匹配结果"""
    skill: Skill
    score: float
    matched_keywords: List[str] = field(default_factory=list)
    match_reason: str = ""


class SkillMatcher:
    """基于关键词/扩展名的技能匹配器，支持多维度加权评分"""

    def match(self, query: str, skills: List[Skill], top_n: int = 5, min_score: float = 0.5) -> List[SkillMatch]:
        """对查询文本进行多维度匹配，返回按评分降序排列的匹配结果

        Args:
            query: 查询文本
            skills: 技能列表
            top_n: 返回数量上限
            min_score: 最低分数
        """
        matches = []
        query_lower = query.lower()
        for skill in skills:
            score, keywords = self._calculate_similarity(query_lower, skill)
            if score >= min_score:
                reason = f"匹配关键词: {', '.join(keywords)}" if keywords else "语义匹配"
                matches.append(SkillMatch(skill=skill, score=score, matched_keywords=keywords, match_reason=reason))
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:top_n]

    def match_by_extension(self, filename: str, ext_map: Dict[str, str], skills: List[Skill]) -> Optional[Skill]:
        """根据文件扩展名精确匹配技能，大小写不敏感

        Args:
            filename: 文件名
            ext_map: 扩展名映射
            skills: 技能列表
        """
        ext = self._extract_extension(filename)
        if not ext:
            return None
        skill_name = ext_map.get(ext.lower())
        if not skill_name:
            return None
        for skill in skills:
            if skill.name == skill_name:
                return skill
        return None

    def _calculate_similarity(self, query: str, skill: Skill) -> tuple:
        """多维度加权评分: 名称(3.0) > 扩展名(2.5) > 关键词(2.0) > 描述词(1.0) > 分类(1.0)"""
        score = 0.0
        matched = []

        # 维度1: 技能名称匹配（权重最高）
        if skill.name.lower() in query:
            score += 3.0
            matched.append(skill.name)

        # 维度2: 声明关键词匹配
        if skill.keywords:
            for kw in skill.keywords:
                if kw.lower() in query:
                    score += 2.0
                    matched.append(kw)

        # 维度3: 文件扩展名匹配
        if skill.file_extensions:
            for ext in skill.file_extensions:
                if ext.lower() in query:
                    score += 2.5
                    matched.append(ext)

        # 维度4: 描述词分词匹配
        for kw in (skill.description.lower() + " " + " ".join(skill.keywords or [])).split():
            kw_lower = kw.strip(".,;:()[]{}\"'").lower()
            if len(kw_lower) >= 2 and kw_lower in query:
                score += 1.0
                if kw_lower not in matched:
                    matched.append(kw_lower)

        # 维度5: 分类匹配
        if skill.category and skill.category.lower() in query:
            score += 1.0
            matched.append(skill.category)

        return score, matched

    @staticmethod
    def _extract_extension(filename: str) -> Optional[str]:
        """从文件名中提取扩展名（含前导点号），无扩展名返回None"""
        if "." not in filename:
            return None
        return filename[filename.rfind("."):]


@dataclass
class SkillUsage:
    """单次技能使用记录"""
    skill_name: str
    task_context: str = ""
    success: bool = True


class SkillContextTracker:
    """会话级技能使用历史追踪器，用于提示词中追加最近使用信息

    LRU上限: _history改用OrderedDict并设置MAX_SESSIONS上限,
    超出时淘汰最久未访问的会话,防止长生命周期应用累积会话导致内存无限增长。
    每个会话内部usage列表仍受MAX_HISTORY条数约束。
    """

    MAX_HISTORY = 20       # 单会话保留的最大usage条数
    MAX_SESSIONS = 100     # _history最多保留的会话数(LRU淘汰)

    def __init__(self):
        # OrderedDict按插入顺序维护会话,move_to_end将最近访问的会话移到末尾,
        # popitem(last=False)淘汰队首(最久未访问)会话,实现LRU语义
        self._history: "OrderedDict[str, List[SkillUsage]]" = OrderedDict()

    def record_usage(self, session_id: str, skill_name: str, task_context: str = "", success: bool = True) -> None:
        """记录技能使用，超过MAX_HISTORY时自动截断单会话条数;

        Args:
            session_id: 会话 ID
            skill_name: 技能名称
            task_context: 任务上下文
            success: 成功
        超过MAX_SESSIONS时按LRU淘汰最久未访问的会话"""
        # 1.命中已有会话: 移到末尾(标记为最近访问),然后追加usage
        if session_id in self._history:
            self._history.move_to_end(session_id)
        usages = self._history.setdefault(session_id, [])
        usages.append(SkillUsage(skill_name=skill_name, task_context=task_context, success=success))
        if len(usages) > self.MAX_HISTORY:
            # in-place截断保留最近MAX_HISTORY条,避免重建list
            del usages[:-self.MAX_HISTORY]

        # 2.会话总数超限,淘汰队首(最久未访问)会话
        if len(self._history) > self.MAX_SESSIONS:
            evicted_sid, _ = self._history.popitem(last=False)
            logger.debug(f"SkillContextTracker session count exceeded limit, LRU evicted session[{evicted_sid}]")

    def get_recent_skills(self, session_id: str, limit: int = 3) -> List[str]:
        """获取最近使用的技能名（去重，按最近使用顺序）;

        Args:
            session_id: 会话 ID
            limit: 数量上限
        访问时同步刷新LRU顺序,将会话移到末尾标记为最近访问"""
        usages = self._history.get(session_id, [])
        if not usages:
            return []
        # 命中会话后移到末尾(仅当存在多会话时才有意义,避免无谓写操作)
        if session_id in self._history:
            self._history.move_to_end(session_id)

        seen, result = set(), []
        for usage in reversed(usages):
            if usage.skill_name not in seen:
                seen.add(usage.skill_name)
                result.append(usage.skill_name)
            if len(result) >= limit:
                break
        return result

    def clear_session(self, session_id: str) -> None:
        """清除指定会话的使用历史

        Args:
            session_id: 会话 ID
        """
        self._history.pop(session_id, None)


class SkillService:
    """Skills领域服务 - 技能查询、匹配、指南获取与提示词生成的统一入口"""

    def __init__(
            self,
            repository: ISkillRepository,
            prompt_cache: Optional["ISessionPromptCache"] = None,
    ):
        """构造函数

        Args:
            repository: 技能仓库
            prompt_cache: 会话级提示词缓存(可选),用于持久化技能指南到Redis,
                避免会话内重复读取技能文件;None时降级为纯内存(向后兼容)
        """
        self._repository = repository
        self._matcher = SkillMatcher()
        self._tracker = SkillContextTracker()
        self._prompt_cache = prompt_cache  # 提示词缓存(可选)
        # L1内存缓存: cache_key → (指南内容, 过期时间); TTL收敛多副本跨进程陈旧窗口
        self._guide_cache: Dict[str, Tuple[str, float]] = {}

    # ── 内部工具方法 ──────────────────────────────────────

    async def _get_visible_skills(self) -> List[Skill]:
        """获取所有可见技能(enabled=True)，集中过滤逻辑"""
        skills = await self._repository.get_all()
        return [s for s in skills if s.enabled]

    async def _get_extension_map(self) -> Dict[str, str]:
        """扩展名→技能名映射（仅enabled技能），每次基于最新技能现算

        不做实例级缓存: 多副本挂载场景下仓库stat指纹失效后立即生效,
        避免任一副本启停后本副本映射陈旧(39技能×少量ext构建为微秒级)。
        """
        ext_map: Dict[str, str] = {}
        for skill in await self._get_visible_skills():
            for ext in skill.file_extensions:
                normalized = ext.lower()
                if not normalized.startswith("."):
                    normalized = f".{normalized}"
                ext_map[normalized] = skill.name
        return ext_map

    # ── 公开查询接口 ──────────────────────────────────────

    async def list_skills(self) -> List[Skill]:
        """列出所有可见技能"""
        return await self._get_visible_skills()

    async def get_skill(self, name: str) -> Optional[Skill]:
        """按名称获取技能（含enabled=False），用于内部指南查询

        Args:
            name: 名称
        """
        return await self._repository.get_by_name(name)

    async def read_asset(self, skill: Skill, relative_path: str) -> Optional[bytes]:
        """读取技能资源(数据库/文件仓储统一入口, 供沙箱同步)

        Args:
            skill: 技能
            relative_path: 相对路径
        """
        try:
            return await self._repository.read_asset(skill.name, relative_path)
        except Exception as e:
            logger.warning(f"Failed to read skill asset[{skill.name}/{relative_path}]: {e}")
            return None

    async def match_skills(self, query: str, top_n: int = 5) -> List[SkillMatch]:
        """根据查询文本智能匹配技能

        Args:
            query: 查询文本
            top_n: 返回数量上限
        """
        skills = await self._get_visible_skills()
        return self._matcher.match(query, skills, top_n)

    async def match_by_filename(self, filename: str) -> Optional[Skill]:
        """根据文件名扩展名精确匹配技能

        Args:
            filename: 文件名
        """
        skills = await self._get_visible_skills()
        ext_map = await self._get_extension_map()
        return self._matcher.match_by_extension(filename, ext_map, skills)

    async def detect_skills_from_attachments(self, filepaths: List[str]) -> List[Skill]:
        """根据附件路径列表检测相关技能，自动去重

        Args:
            filepaths: 文件路径
        """
        skills = await self._get_visible_skills()
        ext_map = await self._get_extension_map()
        seen_names: set = set()
        result: List[Skill] = []
        for filepath in filepaths:
            matched = self._matcher.match_by_extension(filepath, ext_map, skills)
            if matched and matched.name not in seen_names:
                seen_names.add(matched.name)
                result.append(matched)
        return result

    async def get_skill_guide(self, name: str, max_length: int = _MAX_GUIDE_LENGTH) -> Optional[str]:
        """获取技能操作指南，超长时自动截断并附加提示

        两级缓存(L1内存+L2 Redis)避免会话内重复读取技能文件:
        - L1内存: 零延迟,覆盖单次会话内重复获取;带TTL,多副本场景下
          跨副本陈旧窗口收敛为_GUIDE_L1_TTL_SECONDS(2026-10-22 AW轮)
        - L2 Redis: 持久化,覆盖实例重建场景(技能指南为全局共享,非会话级)
        - 无prompt_cache时降级为纯L1内存(向后兼容)

        Args:
            name: 名称
            max_length: 最大长度
        """
        # 0.读取技能元数据(DB/文件仓储均带短缓存), 缓存键纳入技能ID+版本ID,
        # 版本更新后旧键自然失效, 避免跨副本/跨版本脏读
        skill = await self._repository.get_by_name(name)
        if not skill:
            return None
        version_token = f"{skill.skill_id}@{skill.version_id}" if skill.version_id else skill.name
        cache_key = f"{version_token}:{max_length}"

        # 1.L1内存缓存命中(未过期)
        l1_cached = self._guide_cache.get(cache_key)
        if l1_cached:
            content, expire_at = l1_cached
            if time.monotonic() < expire_at:
                logger.debug(f"Skill guide L1 cache hit: skill='{name}'")
                return content
            self._guide_cache.pop(cache_key, None)  # 过期即逐出

        # 2.L2 Redis缓存命中(技能指南为全局共享,使用固定session_id)
        if self._prompt_cache:
            l2_cached = await self._prompt_cache.get(
                _SKILL_GUIDE_GLOBAL_SESSION, "skill_guide", cache_key
            )
            if l2_cached:
                logger.debug(f"Skill guide L2 cache hit (Redis): skill='{name}'")
                # 回写L1加速后续读取
                self._guide_cache[cache_key] = (l2_cached, time.monotonic() + _GUIDE_L1_TTL_SECONDS)
                return l2_cached

        # 3.缓存未命中: 使用已加载的技能正文构建指南
        content = skill.content
        # C4依赖提示: requires.bins声明时前置提示块(门控语义修正后bins不再误禁,
        # 真实可用性以执行环境实测为准, Agent据提示先行验证)
        dep_hint = self._build_dependency_hint(skill)
        if dep_hint:
            content = f"> {dep_hint}\n\n{content}"
        if len(content) > max_length:
            content = content[:max_length] + "\n\n...(指南内容过长已截断，请聚焦关键步骤执行)"

        # 4.回写L1内存缓存(带TTL)
        self._guide_cache[cache_key] = (content, time.monotonic() + _GUIDE_L1_TTL_SECONDS)
        # 5.回写L2 Redis缓存(全局共享,加速跨会话读取)
        if self._prompt_cache:
            await self._prompt_cache.set(
                _SKILL_GUIDE_GLOBAL_SESSION, "skill_guide", cache_key, content
            )
        return content

    @staticmethod
    def _build_dependency_hint(skill: Skill) -> str:
        """构建依赖提示文案(requires.bins/any_bins声明时, 空串表示无)"""
        if not skill.requires:
            return ""
        deps = list(skill.requires.bins or [])
        if skill.requires.any_bins:
            deps.append("(" + " 或 ".join(skill.requires.any_bins) + ")")
        if not deps:
            return ""
        return (
            f"依赖提示: 本技能依赖命令 [{', '.join(deps)}], "
            "可用性以实际执行环境为准——缺失时先安装(或改用其他方法), 不要假设其已存在。"
        )

    # ── 使用历史 ──────────────────────────────────────────

    def record_usage(self, session_id: str, skill_name: str, task_context: str = "", success: bool = True) -> None:
        """记录技能使用历史

        Args:
            session_id: 会话 ID
            skill_name: 技能名称
            task_context: 任务上下文
            success: 成功
        """
        self._tracker.record_usage(session_id, skill_name, task_context, success)

    def get_recent_skills(self, session_id: str, limit: int = 3) -> List[str]:
        """获取会话最近使用的技能名列表

        Args:
            session_id: 会话 ID
            limit: 数量上限
        """
        return self._tracker.get_recent_skills(session_id, limit)

    # ── 缓存管理 ──────────────────────────────────────────

    async def refresh(self) -> None:
        """刷新技能缓存（清除L1/L2指南缓存+重新加载仓库）

        清除两级缓存避免技能文件变更后脏读:
        - L1内存缓存: _guide_cache.clear()
        - L2 Redis缓存: clear_type(__global__, "skill_guide")(TTL=4小时,不主动清除会持续返回旧指南)
        (扩展名映射已改为每次现算,无需清除)
        """
        self._guide_cache.clear()  # 清除L1指南缓存(技能文件可能已变更)
        # 清除L2 Redis缓存(全局共享,技能文件变更时主动失效,避免4小时内脏读)
        if self._prompt_cache:
            await self._prompt_cache.clear_type(_SKILL_GUIDE_GLOBAL_SESSION, "skill_guide")
        await self._repository.refresh()

    def stat_fingerprint(self) -> str:
        """透传仓库stat指纹(同步): 供提示词缓存等同步上下文做新鲜度检查"""
        return self._repository.stat_fingerprint()

    # ── 管理端(系统技能CRUD, C4) ──────────────────────────

    async def admin_list_skills(self) -> List[Skill]:
        """管理端技能列表(含enabled=False, 治理视角)"""
        return await self._repository.get_all()

    async def admin_list_skills_paged(
            self, page: int = 1, page_size: int = 20, q: str = "",
    ) -> tuple:
        """管理端系统技能分页(返回(技能列表, 总数))

        Args:
            page: 页码
            page_size: 每页数量
            q: 查询关键词
        """
        return await self._repository.get_all_paged(page=page, page_size=page_size, q=q)

    async def admin_get_content(self, name: str) -> Optional[str]:
        """管理端读取SKILL.md正文(在线编辑预填)

        Args:
            name: 名称
        """
        skill = await self._repository.get_by_name(name)
        return skill.content if skill else None

    async def admin_set_enabled(self, name: str, enabled: bool) -> Optional[Skill]:
        """管理端启停系统技能(写SKILL.md→双层缓存刷新→提示词索引热更新)

        Returns:
            刷新后的技能对象; 技能不存在/写失败返回None
        """
        from app.domain.skills.cache.prompt_cache import SkillsPromptCache

        if not await self._repository.write_enabled(name, enabled):
            return None
        await self.refresh()
        # 提示词索引同步刷新(管理端变更即时生效, 无需等待进程重启)
        await SkillsPromptCache.refresh(self)
        return await self._repository.get_by_name(name)

    async def admin_update_content(self, name: str, content: str) -> Optional[Skill]:
        """管理端在线编辑SKILL.md正文(frontmatter保留, 写后双层缓存刷新)

        Args:
            name: 名称
            content: 内容
        """
        from app.domain.skills.cache.prompt_cache import SkillsPromptCache

        if not await self._repository.write_content(name, content):
            return None
        await self.refresh()
        await SkillsPromptCache.refresh(self)
        return await self._repository.get_by_name(name)

    # ── 提示词生成 ────────────────────────────────────────

    async def generate_skills_prompt(
            self, session_id: Optional[str] = None, language: Optional[str] = None,
    ) -> str:
        """生成skills_index提示词块，供Agent系统提示使用

        Args:
            session_id: 会话 ID
            language: 工作语言；``None``（开关关闭）保持中文原文
        """
        skills = await self._get_visible_skills()
        if not skills:
            return ""

        english = language not in (None, "zh")
        parts = [
            "<skills_index>\n## Available Skills\n" if english
            else "<skills_index>\n## 可用专业技能\n"
        ]
        for skill in skills:
            info = skill.to_dict_for_prompt(lightweight=True)
            parts.append(f"- `{info['name']}`: {info['description']}\n")

        if english:
            parts.append("\n## Skill usage principles\n")
            parts.append("1. **Match skills before planning (⚠️ mandatory)**: at the start of every task (including each follow-up in the same session), first compare it against the skill list above. If a skill matches, load its guide first and follow it; only plan freely (custom scripts/search/tool composition) when no skill matches. Never skip a skill because \"the task is simple\"\n")
            parts.append("2. **Skills before generic tools**: when generic tools (search/MCP/shell) and a skill can both do the job, **prefer the skill**; fall back to tools only when the skill path fails (missing dependency/API error) and explain the fallback in the result\n")
            parts.append("3. **Reuse skills for follow-ups**: for follow-up questions of the same kind in the same session (even rephrased, e.g. \"What about XX?\" \"And how about YY?\"), **go through the skill path again**; never skip it because \"the previous turn already answered\".\n")
            parts.append("4. **Template output discipline (⚠️ mandatory)**: when the skill guide includes an output template, follow its structure and format strictly. Do not rewrite or overwrite the template after outputting it, and do not output the same reply twice; only fill placeholders with this run's actual data\n")
            parts.append("5. **Attachment-driven**: when the user uploads files, the system auto-detects related skills and injects their guides; **follow the guide** without calling get_skill_guide\n")
            parts.append("6. **Prefer skill scripts**: scripts provided by the skill are already available in the sandbox; run them directly. **Do not install alternative tools** (e.g. pip install/apt-get install)\n")
            parts.append("7. **Direct use**: when the task clearly involves a skill, follow its guide directly\n")
            parts.append("8. **Smart matching**: when unsure which skill to use, call match_skills\n")
            parts.append("9. **Get the guide**: call get_skill_guide only when the system has not auto-injected the guide\n")
            parts.append("10. **Avoid redundancy**: do not call list_skills at the start of every task\n")
        else:
            parts.append("\n## Skills使用原则\n")
            parts.append("1. **任务前置匹配（⚠️强制）**: 每个任务(含同会话的每次追问)开始时，必须先对照上方技能列表判断是否有匹配技能——有匹配则优先加载其指南并按指南执行，**仅当无匹配技能时才允许自主规划流程**(自建脚本/搜索/工具组合)。禁止以\"任务很简单\"为由跳过技能\n")
            parts.append("2. **工具与技能并存时技能优先**: 当通用工具(搜索/MCP/shell)与技能都能完成任务时，**必须优先使用技能**；仅当技能路径执行失败(依赖缺失/接口报错)时才降级到工具方案，并在结果中说明降级原因\n")
            parts.append("3. **同会话追问必须复用技能**: 同一会话中追问同类问题时(即使表述变化，如\"XX呢?\"\"那XX如何?\")，**必须再次走技能路径执行**，严禁因\"上一轮已回答过\"而跳过技能自主规划\n")
            parts.append("4. **模板输出纪律（⚠️强制）**: 技能指南含输出模板时，严格按模板结构与格式输出——严禁输出模板后再\"二次思考\"改写覆盖模板内容，严禁同一回复重复输出两遍模板，只按占位符填入本次实际数据\n")
            parts.append("5. **附件驱动**: 用户上传文件时，系统自动检测相关技能并注入指南，**必须按指南操作**，无需再调用get_skill_guide\n")
            parts.append("6. **优先使用技能脚本**: 技能提供的脚本已在沙箱中可用，直接执行即可，**禁止自行安装替代工具**(如pip install/apt-get install)\n")
            parts.append("7. **直接使用**: 任务明确涉及某Skill时，按其指南直接操作\n")
            parts.append("8. **智能匹配**: 不确定用哪个Skill时，调用match_skills\n")
            parts.append("9. **获取指南**: 仅当系统未自动注入指南时，才调用get_skill_guide\n")
            parts.append("10. **避免冗余**: 不要每次任务开始都调用list_skills\n")

        if session_id:
            recent = self._tracker.get_recent_skills(session_id)
            if recent:
                if english:
                    parts.append(
                        f"\n## Recently used Skills\nUsed in this conversation: "
                        f"{', '.join(f'`{s}`' for s in recent)}\n"
                        f"Reuse the matching skill for follow-up questions; never skip skills and "
                        f"plan on your own.\n"
                    )
                else:
                    parts.append(
                        f"\n## 最近使用的Skills\n本对话最近使用: {', '.join(f'`{s}`' for s in recent)}\n"
                        f"追问同类问题时必须复用对应技能，严禁跳过技能自主规划\n"
                    )

        parts.append("</skills_index>")
        return "".join(parts)

    @staticmethod
    def truncate_guide_for_injection(guide: str, max_length: int = _MAX_INJECTION_LENGTH) -> str:
        """截断指南内容用于上下文注入，防止上下文膨胀

        Args:
            guide: 指南文本
            max_length: 最大长度
        """
        if len(guide) <= max_length:
            return guide
        return guide[:max_length] + "\n\n...(指南内容过长已截断，完整指南可通过get_skill_guide获取)"