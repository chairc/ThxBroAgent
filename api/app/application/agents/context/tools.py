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

"""Agent 工具装配 mixin：MCP/A2A 权限过滤、知识库与本地 Shell 工具、技能加载。"""
import json
import logging
from app.application.drive.service import DriveService
from app.core.features import is_library_agent_tools_enabled
from app.domain.agents.core.llm_tier_router import resolve_fast_llm
from app.domain.agents.tools.drive import DriveTool
from app.domain.agents.tools.knowledge import KnowledgeTool
from app.domain.agents.tools.local_shell import LocalShellTool
from app.domain.app_config.models.app_config import A2AConfig, MCPConfig
from app.domain.automation.models.automation import TaskExecutionEnv, TaskType
from app.domain.identity.models.user import UserRole
from app.domain.sessions.models.session import Session
from app.domain.ports.runtime.providers import get_online_node
from app.domain.ports.runtime.cache_keys import USER_TOOL_CONFIG_KEY_PREFIX as _USER_TOOL_CONFIG_KEY_PREFIX, USER_TOOL_CONFIG_TTL as _USER_TOOL_CONFIG_TTL
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


class AgentToolAssemblyMixin:
    """Agent 工具装配 mixin：MCP/A2A 权限过滤、知识库与本地 Shell 工具、技能加载。"""

    async def _load_selected_skills(self, session) -> List[dict]:
        """加载本轮 / 选择的技能并做服务端校验

        - 仅加载当前用户可访问、已发布且启用的技能
        - 系统/公开技能使用运行时指南(含依赖提示), 个人技能使用统一存储正文
        - 选择仅代表本轮使用, 不安装、不执行脚本
        """
        ids = getattr(self, "_session_selected_skill_ids", {}).pop(session.id, [])
        if not ids:
            return []
        from app.application.skills.service import (
            SkillAccessError,
            SkillCatalogService,
        )
        from app.domain.skills.models.skill_catalog import (
            SKILL_SCOPE_PUBLIC,
            SKILL_SCOPE_SYSTEM,
            SKILL_STATUS_PUBLISHED,
        )

        catalog = SkillCatalogService(uow_factory=self._uow_factory)
        selected: List[dict] = []
        for skill_id in ids:
            try:
                record = await catalog.get_detail(session.user_id or "", skill_id, is_admin=False)
            except SkillAccessError:
                logger.warning(f"session[{session.id}] selected skill[{skill_id}] no access permission, ignored")
                continue
            except Exception as e:
                logger.warning(f"session[{session.id}] loading selected skill[{skill_id}] failed, ignored: {e}")
                continue
            if not record.enabled or record.status != SKILL_STATUS_PUBLISHED:
                logger.info(f"session[{session.id}] selected skill[{record.name}] not enabled/unpublished, ignored")
                continue
            guide = record.content
            if record.scope in (SKILL_SCOPE_SYSTEM, SKILL_SCOPE_PUBLIC):
                try:
                    guide = await self._skill_service.get_skill_guide(record.name) or guide
                except Exception as e:
                    # 指南加载失败时回退record.content,不阻断技能注入
                    logger.debug(f"skill[{record.name}] guide loading failed, falling back to script content: {e}")
            if not guide:
                continue
            selected.append({
                "skill_id": record.id,
                "version_id": record.current_version_id or "",
                "name": record.name,
                "guide": guide,
            })
        return selected

    async def _build_user_tool_config(
            self, user_id: Optional[str]
    ) -> tuple[MCPConfig, A2AConfig]:
        """构建用户级MCP/A2A配置(按权限过滤)

        权限过滤逻辑:
        - 管理员/超管: 返回全部MCP/A2A配置
        - 普通用户: 系统MCP/A2A(category=system)全量 + 已授权平台MCP/A2A

        Redis缓存用户配置(TTL=300s),避免每次_create_task重复查4张表(200~500ms)。
        降级策略: DB不可用或user_id为空时,使用self._mcp_config/self._a2a_config兜底。
        缓存失效: 管理员通过admin接口变更MCP/A2A时主动DEL缓存。

        Args:
            user_id: 会话用户ID

        Returns:
            (filtered_mcp_config, filtered_a2a_config)
        """
        if not user_id:
            return self._mcp_config, self._a2a_config

        # Redis缓存快路径(命中直接反序列化返回,省去4张表DB查询)
        cache_key = f"{_USER_TOOL_CONFIG_KEY_PREFIX}:{user_id}"
        if self._redis_client is not None:
            try:
                cached = await self._redis_client.client.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    mcp_config = MCPConfig(mcpServers=data["mcp"])
                    a2a_config = A2AConfig(a2a_servers=data["a2a"])
                    logger.debug(f"user[{user_id}] MCP/A2A config cache hit")
                    return mcp_config, a2a_config
            except Exception as e:
                logger.warning(f"user[{user_id}] MCP/A2A config cache read failed, falling back to DB: {e}")

        try:
            async with self._uow_factory() as uow:
                # 加载用户信息(判断角色)
                user = await uow.user.get_by_id(user_id)
                if not user:
                    logger.warning(f"user[{user_id}] not found, using default MCP/A2A config")
                    return self._mcp_config, self._a2a_config

                # 管理员/超管: 全局配置 + 本人自建配置(不得加载其他用户自建配置)
                if user.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
                    all_mcp = await uow.mcp_server.get_all_as_config()
                    all_a2a = await uow.a2a_server.get_all_as_config()
                    mcp_config = MCPConfig(mcpServers={
                        name: cfg for name, cfg in all_mcp.mcpServers.items()
                        if cfg.owner_user_id in (None, user_id)
                    })
                    a2a_config = A2AConfig(a2a_servers=[
                        cfg for cfg in all_a2a.a2a_servers
                        if cfg.owner_user_id in (None, user_id)
                    ])
                    result = (mcp_config, a2a_config)
                else:
                    # 普通用户: 系统/已授权平台(全局) + 本人自建
                    all_mcp = await uow.mcp_server.get_all_as_config()
                    permitted_mcp_names = await uow.permission.get_user_mcp_permissions(user_id)
                    filtered_mcp = {}
                    for name, cfg in all_mcp.mcpServers.items():
                        if cfg.owner_user_id == user_id:
                            filtered_mcp[name] = cfg
                        elif cfg.owner_user_id is None and cfg.category == "system":
                            filtered_mcp[name] = cfg
                        elif (cfg.owner_user_id is None and cfg.category == "platform"
                              and name in permitted_mcp_names):
                            filtered_mcp[name] = cfg

                    # A2A同理
                    all_a2a = await uow.a2a_server.get_all_as_config()
                    permitted_a2a_ids = await uow.permission.get_user_a2a_permissions(user_id)
                    filtered_a2a = []
                    for cfg in all_a2a.a2a_servers:
                        if cfg.owner_user_id == user_id:
                            filtered_a2a.append(cfg)
                        elif cfg.owner_user_id is None and cfg.category == "system":
                            filtered_a2a.append(cfg)
                        elif (cfg.owner_user_id is None and cfg.category == "platform"
                              and cfg.id in permitted_a2a_ids):
                            filtered_a2a.append(cfg)

                    logger.info(
                        f"user[{user_id}] MCP/A2A permission filtering: "
                        f"MCP {len(filtered_mcp)}/{len(all_mcp.mcpServers)}, "
                        f"A2A {len(filtered_a2a)}/{len(all_a2a.a2a_servers)}"
                    )
                    result = (MCPConfig(mcpServers=filtered_mcp), A2AConfig(a2a_servers=filtered_a2a))

                # 写入Redis缓存(失败仅警告,不影响功能)
                if self._redis_client is not None:
                    try:
                        # Pydantic model_dump()递归转dict,确保JSON可序列化
                        cache_data = json.dumps({
                            "mcp": result[0].model_dump()["mcpServers"],
                            "a2a": result[1].model_dump()["a2a_servers"],
                        })
                        await self._redis_client.client.set(cache_key, cache_data, ex=_USER_TOOL_CONFIG_TTL)
                        logger.debug(f"user[{user_id}] MCP/A2A config cached (TTL={_USER_TOOL_CONFIG_TTL}s)")
                    except Exception as e:
                        logger.warning(f"user[{user_id}] MCP/A2A config cache write failed: {e}")

                return result

        except Exception as e:
            logger.warning(f"failed to load user MCP/A2A config, degraded to default config: {e}")
            return self._mcp_config, self._a2a_config

    async def _build_user_knowledge_tool(
            self, user_id: Optional[str], kb_ids: Optional[List[str]] = None,
    ) -> Optional[KnowledgeTool]:
        """构建用户级知识库工具(按需注入)

        检索范围恒为该用户属主的知识库(隔离红线);
        kb_ids为会话挂载白名单(空=全部启用库, 由服务层按属主+enabled硬过滤);
        未注入服务/无user_id/无启用库/DB异常时返回None(工具与提示词零注入)。
        """
        if not self._knowledge_service or not user_id:
            return None
        try:
            async with self._uow_factory() as uow:
                enabled_count = await uow.knowledge.count_enabled_knowledge_bases(user_id)
            if enabled_count <= 0:
                return None
            reranker, expansion_groups = self._build_retrieval_semantics()
            return KnowledgeTool(
                knowledge_service=self._knowledge_service,
                user_id=user_id,
                kb_ids=list(kb_ids) if kb_ids else None,
                reranker=reranker,
                expansion_groups=expansion_groups,
            )
        except Exception as e:
            logger.warning(f"build user[{user_id}] knowledge base tools failed (degraded to no injection): {e}")
            return None

    async def _build_user_drive_tool(
            self, user_id: Optional[str], session_id: str,
    ) -> Optional[DriveTool]:
        """构建用户级文件库工具(按需注入)

        仅在 `LIBRARY_AGENT_TOOLS_ENABLED` 开启且文件存储可用时注入；
        读写范围由 DriveService 按用户权限过滤，修改额外要求会话级授权。
        """
        if not is_library_agent_tools_enabled() or not user_id:
            return None
        file_storage = getattr(self, "_file_storage", None)
        if file_storage is None:
            return None
        try:
            return DriveTool(
                drive_service=DriveService(
                    uow_factory=self._uow_factory,
                    file_storage=file_storage,
                ),
                user_id=user_id,
                session_id=session_id,
            )
        except Exception as e:
            logger.warning(f"build user[{user_id}] drive tools failed (degraded to no injection): {e}")
            return None

    def _build_retrieval_semantics(self, fallback_llm: Optional[Any] = None) -> tuple:
        """构建C3检索语义化组件(LLM重排器+扩展词组, 三线检索工具共用)

        rerank关闭(retrieval_rerank_enabled=False)或默认档位与回落档位均无可用LLM时
        reranker=None, 检索行为对齐既有+仅L1扩展词; LLM重排失败在reranker内部降级原序。

        Args:
            fallback_llm: 平台轻量档均缺失时的回落LLM(如本轮个人模型)
        """
        from app.domain.agents.retrieval import LLMReranker

        reranker = None
        if self._agent_config.retrieval_rerank_enabled:
            rerank_llm = resolve_fast_llm(
                self._fast_llm, self._planner_llm, self._llm,  # E1: fast→planner→main 轻量档
            ) or fallback_llm
            if rerank_llm is not None:
                reranker = LLMReranker(
                    llm=rerank_llm,
                    json_parser=self._json_parser,
                )
        expansion_groups = self._agent_config.query_expansion_groups or None
        return reranker, expansion_groups

    async def _build_local_shell_tool(
            self, user_id: str, session_id: str, local_prefs: Optional[dict] = None,
            client_origin: str = "web",
    ) -> Optional[LocalShellTool]:
        """构建用户本地节点Shell工具(按需注入)

        用户桌面连接器EXE在线(Redis在线表)时注入local_shell_execute工具,
        赋予会话"在用户本机执行命令"能力(Manus My Computer模式最小切片);
        离线/Redis异常时返回None(工具与提示词零注入,不影响既有会话)。

        local_prefs为会话级作用域(W2): mode(审批模式)+dirs(工作空间目录子集),
        命令帧透传节点侧生效; None/空=节点默认行为(WorkBuddy"每任务选择")。
        client_origin(AP): 会话客户端来源——desktop不注入OSS交付闭包
        (本机文件交付走local_open_file本地打开/预览原模式), web注入
        (local_upload_file上传会话附件)。
        """
        if not user_id:
            return None
        try:
            from app.domain.ports.runtime.providers import create_local_node_sandbox

            node = await get_online_node(user_id)
            if not node:
                return None
            sandbox = create_local_node_sandbox(
                node_id=node["node_id"], hostname=node.get("hostname", ""),
                authorized_dirs=node.get("authorized_dirs", ""),
                approval_mode=(local_prefs or {}).get("mode", ""),
                workspace_dirs=(local_prefs or {}).get("dirs") or None,
            )

            # AN(47301163实证): 本机文件→会话附件交付回调——OSS上传+session.files
            # 登记(upsert按路径幂等), 与file工具事件桥同构; 闭包注入保持工具层
            # 领域纯净(依赖倒置)。同步失败上抛由工具层转为结构化错误。
            # AP: 仅web会话注入——桌面会话交付不经OSS(local_open_file原模式)
            delivery = None
            if client_origin != "desktop":

                async def _deliver_local_file(filename: str, data: bytes, source_path: str) -> dict:
                    import io
                    from fastapi import UploadFile as FastAPIUploadFile
                    upload = FastAPIUploadFile(file=io.BytesIO(data), filename=filename)
                    upload.size = len(data)
                    file = await self._file_storage.upload_file(upload)
                    file.filepath = source_path.replace("\\", "/")
                    file.sync_status = "SYNCED"
                    file.source = "attachment"
                    file.is_final = True  # BG: 交付即最终交付物(LLM复述URL进attachments时按key复用零升级)
                    async with self._uow_factory() as uow:
                        await uow.session.upsert_file(session_id, file)
                    logger.info(
                        f"session[{session_id}] local file delivery completed: {filename}"
                        f" ({len(data)} bytes, oss_key={file.key})"
                    )
                    return {
                        "key": file.key,
                        "url": await self._file_storage.get_download_url(file.id),
                        "filepath": file.filepath,
                        "size": file.size,
                    }

                delivery = _deliver_local_file

            logger.info(
                f"user[{user_id}] local node online ({node['node_id']}), injecting local_shell tool into session"
                f" (source={client_origin})"
            )
            return LocalShellTool(
                sandbox=sandbox, delivery=delivery, client_origin=client_origin,
            )
        except Exception as e:
            logger.warning(f"build user[{user_id}] local node tools failed (degraded to no injection): {e}")
            return None

    async def _resolve_prefer_local(self, session: Session) -> bool:
        """解析会话是否为本机目标环境(S4: 定时任务execution_env=local_node)

        仅定时任务会话查询任务配置; 普通会话/模板任务/任务已删除/查询异常
        一律False(默认云端+节点在线自动附加本地工具, 既有行为不变)。
        """
        if session.automation_task_type != TaskType.SCHEDULED.value or not session.automation_task_id:
            return False
        try:
            async with self._uow_factory() as uow:
                task = await uow.scheduled_task.get_by_id(session.automation_task_id)
        except Exception as e:
            logger.warning(f"session[{session.id}] task execution environment resolution failed (degraded to cloud): {e}")
            return False
        return task is not None and task.execution_env == TaskExecutionEnv.LOCAL_NODE
