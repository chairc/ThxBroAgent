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

"""资产处置子服务：影响面预检、处置计划、资产总览、转移与孤儿资产归档。"""
from app.application.admin.models import AdminArchiveOrphanSkillsResponse, AdminAssetBotImpact, AdminAssetDispositionItem, AdminAssetImpactResponse, AdminAssetInboundImpact, AdminAssetOverviewResponse, AdminAssetOwnerItem, AdminAssetTypeSummary, AdminOrphanAssetGroup, AdminOrphanAssetsResponse, AdminOwnershipTransferResponse, PaginationMeta
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.core.timeutil import utc_now
from app.domain.bots.models.bot import BotStatus, BotVisibility
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from datetime import timedelta
from typing import Dict, List, Optional
from urllib.parse import urlparse
from app.application.admin.base import AdminSubService, logger
from app.core.i18n import localize_message, localized


class AssetAdminService(AdminSubService):
    """资产处置子服务：影响面预检、处置计划、资产总览、转移与孤儿资产归档。"""

    async def dispose_owned_assets(
            self, uow: IUnitOfWork, user: User, operator_id: Optional[str],
            archive_assets: bool, force_public: bool, revoke_inbound: bool,
    ) -> Dict[str, int]:
        """删除前资源级处置(批量单语句, 不逐条加载)

        archive_assets=true 的处置策略:
        - 入站凭证: 吊销(凭证随人失效, 不可转交);
        - Bot: 归档并转交操作者(保留数据与审计链路);
        - 自建MCP/A2A: 停用并转交操作者(配置与凭证保留, 可恢复);
        - 个人技能: 归档(技能无用户外键, 保留属主值作审计线索)。

        定向放行位(force_public/revoke_inbound)保持原语义, 仅处置点名资产。
        """
        disposed = {
            "bots_archived_transferred": 0,
            "mcp_servers_disabled_transferred": 0,
            "a2a_servers_disabled_transferred": 0,
            "skills_archived": 0,
            "inbound_clients_revoked": 0,
        }
        if not (archive_assets or force_public or revoke_inbound):
            return disposed
        if (archive_assets or force_public) and not operator_id:
            raise BadRequestError("Missing operator, assets cannot be handed over")

        # 凭证吊销必须先于Bot改属: 批量吊销按 Bot 当前 owner 匹配
        if archive_assets or revoke_inbound:
            disposed["inbound_clients_revoked"] = (
                await uow.a2a_inbound.revoke_active_by_bot_owner(user.id, utc_now())
            )

        if archive_assets:
            disposed["bots_archived_transferred"] = (
                await uow.bot.archive_and_transfer_by_owner(user.id, operator_id)
            )
            disposed["mcp_servers_disabled_transferred"] = (
                await uow.mcp_server.archive_and_transfer_by_owner(user.id, operator_id)
            )
            disposed["a2a_servers_disabled_transferred"] = (
                await uow.a2a_server.archive_and_transfer_by_owner(user.id, operator_id)
            )
            disposed["skills_archived"] = (
                await uow.skill_catalog.archive_personal_by_owner(user.id)
            )
            return disposed

        # 兼容定向放行位: 仅公开Bot归档转交(私有资产仍由精确阻断提示)
        if force_public:
            bots = await uow.bot.list_visible(
                user.id, user.role.value, scope="mine", include_archived=True,
            )
            for bot in bots:
                if bot.visibility != BotVisibility.PUBLIC:
                    continue
                if await uow.bot.update_bot(
                        bot.id, {"status": BotStatus.ARCHIVED.value, "owner_user_id": operator_id},
                ):
                    disposed["bots_archived_transferred"] += 1
        return disposed

    @staticmethod
    def deletion_blockers(
            impact: AdminAssetImpactResponse, force_public: bool, revoke_inbound: bool,
            locale: Optional[str] = None,
    ) -> List[str]:
        """未开启全量归档时的精确阻断项(逐类资产给出对应放行位)

        Args:
            impact: 资产影响面
            force_public: 是否已显式放行公开 Bot
            revoke_inbound: 是否已显式放行活跃入站凭证
            locale: 请求语言（阻断文案按此渲染）
        """
        blockers: List[str] = []
        if impact.bots.public and not force_public:
            blockers.append(AssetAdminService._t(
                localized(
                    "{count} public Bots must be transferred or unpublished first (or force_public=true)",
                    count=impact.bots.public,
                ),
                locale,
            ))
        if impact.inbound_clients.active_last_30d and not revoke_inbound:
            blockers.append(AssetAdminService._t(
                localized(
                    "{count} inbound credentials active in the last 30 days must be revoked first (or revoke_inbound=true)",
                    count=impact.inbound_clients.active_last_30d,
                ),
                locale,
            ))
        others = (
            impact.bots.private + impact.bots.team
            + impact.mcp_servers + impact.a2a_servers + impact.skills_personal
        )
        if others:
            blockers.append(AssetAdminService._t(
                localized(
                    "{count} private assets (private/team Bots, custom MCP/A2A, personal skills) "
                    "must be transferred or archived (archive_assets=true)",
                    count=others,
                ),
                locale,
            ))
        return blockers

    @staticmethod
    def _t(source, locale: Optional[str]) -> str:
        """按请求语言渲染英文源文案

        Args:
            source: 英文源文案或 `localized(...)` 构造的动态文案
            locale: 请求语言；`None` 走默认语言

        Returns:
            目标语言文案
        """
        return localize_message(source, locale)

    async def get_user_asset_impact(
            self, user_id: str, locale: Optional[str] = None,
    ) -> AdminAssetImpactResponse:
        """获取用户资产影响面(删除前预检,只读统计)

        Args:
            user_id: 用户 ID
            locale: 请求语言（处置方案文案按此渲染）
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            return await self.collect_asset_impact(uow, user_id, locale)

    async def collect_asset_impact(
            self, uow: IUnitOfWork, user_id: str, locale: Optional[str] = None,
    ) -> AdminAssetImpactResponse:
        """汇总用户资产影响面(全部走仓库层SQL聚合,不加载整表)"""
        now = utc_now()
        bot_impact = await uow.bot.impact_by_owner(user_id)
        inbound_impact = await uow.a2a_inbound.impact_by_owner(
            user_id, now - timedelta(days=30),
        )
        last_used_at = inbound_impact.get("last_used_at_max")
        impact = AdminAssetImpactResponse(
            user_id=user_id,
            exists=True,
            bots=AdminAssetBotImpact(**bot_impact),
            mcp_servers=await uow.mcp_server.count_by_owner(user_id),
            a2a_servers=await uow.a2a_server.count_by_owner(user_id),
            skills_personal=await uow.skill_catalog.count_personal_by_owner(user_id),
            inbound_clients=AdminAssetInboundImpact(
                total=int(inbound_impact.get("total") or 0),
                active_last_30d=int(inbound_impact.get("active_last_30d") or 0),
                last_used_at_max=last_used_at.isoformat() if last_used_at else None,
            ),
            sessions_last_7d=await uow.session.count_created_since_for_user(
                user_id, now - timedelta(days=7),
            ),
        )
        impact.disposition = self.build_disposition_plan(impact, locale)
        return impact

    @staticmethod
    def build_disposition_plan(
            impact: AdminAssetImpactResponse,
            locale: Optional[str] = None,
    ) -> List[AdminAssetDispositionItem]:
        """生成删号处置方案(确认前即可看清每类资产会怎么处置)

        Args:
            impact: 资产影响面
            locale: 请求语言（标签与说明按此渲染）
        """
        plan: List[AdminAssetDispositionItem] = []
        if impact.bots.total:
            parts = []
            if impact.bots.private:
                parts.append(AssetAdminService._t(
                    localized("{count} private", count=impact.bots.private), locale,
                ))
            if impact.bots.team:
                parts.append(AssetAdminService._t(
                    localized("{count} team", count=impact.bots.team), locale,
                ))
            if impact.bots.public:
                parts.append(AssetAdminService._t(
                    localized("{count} public", count=impact.bots.public), locale,
                ))
            plan.append(AdminAssetDispositionItem(
                asset_type="bot",
                label="Bot",
                total=impact.bots.total,
                action="archive_transfer",
                action_label=AssetAdminService._t(
                    localized("Archive and transfer to super admin"), locale,
                ),
                detail=" / ".join(parts),
            ))
        if impact.mcp_servers:
            plan.append(AdminAssetDispositionItem(
                asset_type="mcp",
                label=AssetAdminService._t(localized("Custom MCP"), locale),
                total=impact.mcp_servers,
                action="disable_transfer",
                action_label=AssetAdminService._t(
                    localized("Disable and transfer to super admin"), locale,
                ),
                detail=AssetAdminService._t(
                    localized("Configuration and credentials retained; recoverable"), locale,
                ),
            ))
        if impact.a2a_servers:
            plan.append(AdminAssetDispositionItem(
                asset_type="a2a",
                label=AssetAdminService._t(localized("Custom A2A"), locale),
                total=impact.a2a_servers,
                action="disable_transfer",
                action_label=AssetAdminService._t(
                    localized("Disable and transfer to super admin"), locale,
                ),
                detail=AssetAdminService._t(
                    localized("Configuration and credentials retained; recoverable"), locale,
                ),
            ))
        if impact.skills_personal:
            plan.append(AdminAssetDispositionItem(
                asset_type="skill",
                label=AssetAdminService._t(localized("Personal skills"), locale),
                total=impact.skills_personal,
                action="archive",
                action_label=AssetAdminService._t(localized("Archive"), locale),
                detail=AssetAdminService._t(
                    localized("Audit trail retained; quota released"), locale,
                ),
            ))
        if impact.inbound_clients.total:
            plan.append(AdminAssetDispositionItem(
                asset_type="inbound",
                label=AssetAdminService._t(localized("Inbound credentials"), locale),
                total=impact.inbound_clients.total,
                action="revoke",
                action_label=AssetAdminService._t(localized("Revoke"), locale),
                detail=AssetAdminService._t(
                    localized(
                        "Inbound {count} active in last 30 days",
                        count=impact.inbound_clients.active_last_30d,
                    ),
                    locale,
                ),
            ))
        return plan

    async def get_asset_overview(
            self, page: int = 1, page_size: int = 20,
            search: Optional[str] = None, role: Optional[str] = None,
    ) -> AdminAssetOverviewResponse:
        """资产总览(超管): 类型维度汇总 + 属主维度分页明细

        固定 6 条聚合查询(用户页 + 5 类资产按属主分组), 不逐用户查询,
        避免 N+1; 只输出计数与用户基础信息, 不返回 URL/凭证/资产明细。

        Args:
            page: 页码
            page_size: 每页数量
            search: 搜索
            role: 角色
        """
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size
        async with self._uow_factory() as uow:
            users, total = await uow.user.get_all_paginated(
                offset, page_size, None, None, role, search,
            )
            bot_rows = await uow.bot.count_by_owner_grouped()
            mcp_rows = await uow.mcp_server.count_by_owner_grouped()
            a2a_rows = await uow.a2a_server.count_by_owner_grouped()
            skill_rows = await uow.skill_catalog.count_personal_by_owner_grouped()
            inbound_rows = await uow.a2a_inbound.count_by_bot_owner_grouped(
                utc_now() - timedelta(days=30),
            )

        bots_by_owner: Dict[str, Dict[str, int]] = {}
        for owner, visibility, count in bot_rows:
            bots_by_owner.setdefault(owner, {})[visibility] = count
        mcp_by_owner = dict(mcp_rows)
        a2a_by_owner = dict(a2a_rows)
        skills_by_owner = dict(skill_rows)
        inbound_by_owner = {owner: (total_, active) for owner, total_, active in inbound_rows}

        summary = AdminAssetTypeSummary(
            bots_total=sum(sum(v.values()) for v in bots_by_owner.values()),
            bots_private=sum(v.get(BotVisibility.PRIVATE.value, 0) for v in bots_by_owner.values()),
            bots_team=sum(v.get(BotVisibility.TEAM.value, 0) for v in bots_by_owner.values()),
            bots_public=sum(v.get(BotVisibility.PUBLIC.value, 0) for v in bots_by_owner.values()),
            mcp_servers=sum(mcp_by_owner.values()),
            a2a_servers=sum(a2a_by_owner.values()),
            skills_personal=sum(skills_by_owner.values()),
            inbound_clients=sum(t for t, _ in inbound_by_owner.values()),
            inbound_clients_active_30d=sum(a for _, a in inbound_by_owner.values()),
        )
        summary.total = (
            summary.bots_total + summary.mcp_servers + summary.a2a_servers
            + summary.skills_personal + summary.inbound_clients
        )

        items: List[AdminAssetOwnerItem] = []
        for u in users:
            bot_counts = bots_by_owner.get(u.id, {})
            bots_private = bot_counts.get(BotVisibility.PRIVATE.value, 0)
            bots_team = bot_counts.get(BotVisibility.TEAM.value, 0)
            bots_public = bot_counts.get(BotVisibility.PUBLIC.value, 0)
            mcp_count = mcp_by_owner.get(u.id, 0)
            a2a_count = a2a_by_owner.get(u.id, 0)
            skill_count = skills_by_owner.get(u.id, 0)
            inbound_count = inbound_by_owner.get(u.id, (0, 0))[0]
            items.append(AdminAssetOwnerItem(
                user_id=u.id,
                username=u.username,
                display_name=u.display_name,
                role=u.role.value,
                is_active=u.is_active,
                bots_private=bots_private,
                bots_team=bots_team,
                bots_public=bots_public,
                mcp_servers=mcp_count,
                a2a_servers=a2a_count,
                skills_personal=skill_count,
                inbound_clients=inbound_count,
                total=bots_private + bots_team + bots_public + mcp_count
                + a2a_count + skill_count + inbound_count,
            ))

        total_pages = (total + page_size - 1) // page_size if page_size else 0
        return AdminAssetOverviewResponse(
            summary=summary,
            items=items,
            pagination=PaginationMeta(
                page=page, page_size=page_size, total=total, total_pages=total_pages,
            ),
        )

    @staticmethod
    def has_assets(impact: AdminAssetImpactResponse) -> bool:
        """是否存在需处置的自建资产(Bot/MCP/A2A/技能/入站凭证)"""
        return bool(
            impact.bots.total
            or impact.mcp_servers
            or impact.a2a_servers
            or impact.skills_personal
            or impact.inbound_clients.total
        )

    @staticmethod
    def delete_block_remediation(locale: Optional[str] = None) -> List[str]:
        """删除阻断时的处置建议(人读文本)

        Args:
            locale: 请求语言（建议文案按此渲染）
        """
        return [
            AssetAdminService._t(
                localized(
                    "Public Bots must be transferred to another user or unpublished first "
                    "(or a super admin can pass force_public=true to force deletion)",
                ),
                locale,
            ),
            AssetAdminService._t(
                localized(
                    "Active inbound credentials must be revoked first "
                    "(or a super admin can pass revoke_inbound=true to confirm they expire with the deletion)",
                ),
                locale,
            ),
            AssetAdminService._t(
                localized(
                    "Private Bots, custom MCP/A2A and personal skills must be transferred first, "
                    "or a super admin can pass archive_assets=true to archive and hand them over "
                    "(batch SQL disposition; no data deleted)",
                ),
                locale,
            ),
        ]

    # ==================== 所有权转移(管理端, 仅超管) ====================

    async def transfer_bot(
            self, bot_id: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """转移 Bot 所有权(仅改 owner, 不改配置/版本/ACL/入站凭证)

        规则:
        - 平台/系统 Bot(owner 为空)不支持转移;
        - 接收人必须存在且启用, 且不能是当前属主;
        - Bot 绑定 A2A 且该 A2A 属于第三人时拒绝(需先转移 A2A, 避免跨用户借用凭证);
        - bot_versions / active_version_id / bot_acl / 入站凭证全部保持原样,
          转移后新属主可管理, 旧属主失去管理权(除非仍在 ACL 中)。

        Args:
            bot_id: 机器人 ID
            to_user_id: 目标用户 ID
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError(localized("Bot [{bot_id}] not found", bot_id=bot_id))
            if not bot.owner_user_id:
                raise BadRequestError("Platform/system Bots have no personal owner and cannot be transferred")
            await self.validate_transfer_target(
                uow, to_user_id, bot.owner_user_id, "Bot",
            )
            if bot.a2a_server_id:
                a2a = await uow.a2a_server.get_by_id(bot.a2a_server_id)
                if a2a and a2a.owner_user_id and a2a.owner_user_id != to_user_id:
                    raise BadRequestError(
                        localized("The A2A service [{a2a_server_id}] bound to this Bot belongs to another user, transfer that A2A service before transferring the Bot", a2a_server_id=bot.a2a_server_id),
                    )
            if not await uow.bot.update_bot(bot_id, {"owner_user_id": to_user_id}):
                raise NotFoundError(localized("Bot [{bot_id}] not found", bot_id=bot_id))
            previous_owner = bot.owner_user_id

        logger.info(
            "admin_audit action=transfer_bot operator=%s bot=%s from=%s to=%s",
            operator_id, bot_id, previous_owner, to_user_id,
        )
        return AdminOwnershipTransferResponse(
            kind="bot",
            id=bot_id,
            name=bot.name,
            previous_owner_user_id=previous_owner,
            owner_user_id=to_user_id,
        )

    async def transfer_user_mcp_server(
            self, server_name: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """转移用户自建 MCP 所有权(仅改 owner, 配置与凭证原样保留)

        Args:
            server_name: 服务端名称
            to_user_id: 目标用户 ID
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            config = await uow.mcp_server.get_by_name(server_name)
            if not config:
                raise NotFoundError(localized("MCP service [{server_name}] not found", server_name=server_name))
            if not config.owner_user_id:
                raise BadRequestError("Use the original admin endpoints for platform services")
            await self.validate_transfer_target(
                uow, to_user_id, config.owner_user_id,
            )
            previous_owner = config.owner_user_id
            if not await uow.mcp_server.transfer_owner(server_name, to_user_id):
                raise NotFoundError(localized("MCP service [{server_name}] not found", server_name=server_name))
            display_name = config.description or server_name

        # 新旧属主的工具快照都要失效(旧属主不再加载, 新属主立即可见)
        await invalidate_user_tool_config(previous_owner)
        await invalidate_user_tool_config(to_user_id)
        logger.info(
            "admin_audit action=transfer_user_service kind=mcp operator=%s target=%s from=%s to=%s",
            operator_id, server_name, previous_owner, to_user_id,
        )
        return AdminOwnershipTransferResponse(
            kind="mcp",
            id=server_name,
            name=display_name,
            previous_owner_user_id=previous_owner,
            owner_user_id=to_user_id,
        )

    async def transfer_user_a2a_server(
            self, server_id: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """转移用户自建 A2A 所有权(仅改 owner, 凭证原样保留)

        注意: 跨组织调用场景下凭证不随之轮换, 需由新属主自行轮换 auth_config。

        Args:
            server_id: 服务端 ID
            to_user_id: 目标用户 ID
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            config = await uow.a2a_server.get_by_id(server_id)
            if not config:
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            if not config.owner_user_id:
                raise BadRequestError("Use the original admin endpoints for platform services")
            await self.validate_transfer_target(
                uow, to_user_id, config.owner_user_id,
            )
            previous_owner = config.owner_user_id
            if not await uow.a2a_server.transfer_owner(server_id, to_user_id):
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            display_name = urlparse(config.base_url).hostname or server_id

        await invalidate_user_tool_config(previous_owner)
        await invalidate_user_tool_config(to_user_id)
        logger.info(
            "admin_audit action=transfer_user_service kind=a2a operator=%s target=%s from=%s to=%s",
            operator_id, server_id, previous_owner, to_user_id,
        )
        return AdminOwnershipTransferResponse(
            kind="a2a",
            id=server_id,
            name=display_name,
            previous_owner_user_id=previous_owner,
            owner_user_id=to_user_id,
        )

    @staticmethod
    async def validate_transfer_target(
            uow: IUnitOfWork, to_user_id: str, current_owner: Optional[str],
    ) -> None:
        """转移接收人校验: 必须存在、启用, 且不同于当前属主"""
        target = await uow.user.get_by_id(to_user_id)
        if not target:
            raise BadRequestError(localized("Recipient [{to_user_id}] not found", to_user_id=to_user_id))
        if not target.is_active:
            raise BadRequestError(localized("Recipient [{to_user_id}] has been disabled and cannot receive assets", to_user_id=to_user_id))
        if current_owner and current_owner == to_user_id:
            raise BadRequestError(localized(
                "The asset already belongs to this user, no transfer is needed",
            ))

    # ==================== 孤儿资产报告与清理(管理端, 仅超管) ====================

    async def get_orphan_assets(
            self, sample_limit: int = 20,
    ) -> AdminOrphanAssetsResponse:
        """盘点属主已不存在的资产(只读, 不自动删数据)

        覆盖: 个人技能(无外键) / Bot / 自建MCP / 自建A2A / 绑定了已删除Bot的会话。

        Args:
            sample_limit: 采样上限
        """
        async with self._uow_factory() as uow:
            skill_total = await uow.skill_catalog.count_orphan_skills()
            skill_sample = await uow.skill_catalog.list_orphan_skill_sample(sample_limit)
            bot_total = await uow.bot.count_orphan_owner()
            bot_sample = await uow.bot.list_orphan_owner_sample(sample_limit)
            mcp_total = await uow.mcp_server.count_orphan_owner()
            mcp_sample = await uow.mcp_server.list_orphan_owner_sample(sample_limit)
            a2a_total = await uow.a2a_server.count_orphan_owner()
            a2a_sample = await uow.a2a_server.list_orphan_owner_sample(sample_limit)
            session_total = await uow.session.count_orphan_bot_bindings()
            session_sample = await uow.session.list_orphan_bot_binding_sample(sample_limit)

        return AdminOrphanAssetsResponse(
            skills=AdminOrphanAssetGroup(
                total=skill_total,
                sample=[f"{name} (owner={owner})" for _, name, owner in skill_sample],
            ),
            bots=AdminOrphanAssetGroup(
                total=bot_total,
                sample=[f"{name} (id={bot_id}, owner={owner})" for bot_id, name, owner in bot_sample],
            ),
            mcp_servers=AdminOrphanAssetGroup(
                total=mcp_total,
                sample=[f"{name} (owner={owner})" for name, owner in mcp_sample],
            ),
            a2a_servers=AdminOrphanAssetGroup(
                total=a2a_total,
                sample=[f"{server_id} (owner={owner})" for server_id, owner in a2a_sample],
            ),
            session_bot_bindings=AdminOrphanAssetGroup(
                total=session_total,
                sample=[f"session={sid} bot={bid}" for sid, bid in session_sample],
            ),
        )

    async def archive_orphan_skills(
            self, operator_id: Optional[str] = None,
    ) -> AdminArchiveOrphanSkillsResponse:
        """归档属主已不存在的个人技能(不删数据, 保留申诉/导出窗口)

        Args:
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            archived = await uow.skill_catalog.archive_orphan_skills()
        logger.info(
            "admin_audit action=archive_orphan_skills operator=%s archived=%s",
            operator_id, archived,
        )
        return AdminArchiveOrphanSkillsResponse(archived=archived)
