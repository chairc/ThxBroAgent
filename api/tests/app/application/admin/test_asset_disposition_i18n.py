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

"""删号资产处置方案的中英渲染（标签/动作/说明/阻断与建议）"""
from app.application.admin.dto.assets import (
    AdminAssetBotImpact,
    AdminAssetImpactResponse,
    AdminAssetInboundImpact,
)
from app.application.admin.services.asset_admin_service import AssetAdminService


def _impact() -> AdminAssetImpactResponse:
    return AdminAssetImpactResponse(
        user_id="u-1",
        exists=True,
        bots=AdminAssetBotImpact(total=3, private=1, team=1, public=1),
        mcp_servers=1,
        a2a_servers=1,
        skills_personal=2,
        inbound_clients=AdminAssetInboundImpact(total=2, active_last_30d=1),
    )


def test_disposition_plan_renders_per_locale() -> None:
    zh = {item.asset_type: item for item in AssetAdminService.build_disposition_plan(_impact(), "zh-CN")}
    en = {item.asset_type: item for item in AssetAdminService.build_disposition_plan(_impact(), "en-US")}

    assert zh["bot"].action_label == "归档并转交超管"
    assert zh["bot"].detail == "私有1 / 团队1 / 公开1"
    assert zh["mcp"].label == "自建MCP" and zh["mcp"].detail == "配置与凭证保留,可恢复"
    assert zh["a2a"].label == "自建A2A"
    assert zh["skill"].label == "个人技能" and zh["skill"].action_label == "归档"
    assert zh["inbound"].detail == "其中近30天活跃1个" and zh["inbound"].action_label == "吊销"

    assert en["bot"].action_label == "Archive and transfer to super admin"
    assert en["bot"].detail == "1 private / 1 team / 1 public"
    assert en["mcp"].label == "Custom MCP"
    assert en["mcp"].detail == "Configuration and credentials retained; recoverable"
    assert en["a2a"].label == "Custom A2A"
    assert en["skill"].label == "Personal skills" and en["skill"].action_label == "Archive"
    assert en["inbound"].detail == "Inbound 1 active in last 30 days"
    assert en["inbound"].action_label == "Revoke"


def test_blockers_and_remediation_follow_locale() -> None:
    zh_blockers = AssetAdminService.deletion_blockers(_impact(), False, False, "zh-CN")
    en_blockers = AssetAdminService.deletion_blockers(_impact(), False, False, "en-US")

    assert zh_blockers[0] == "1个公开Bot需先转移/下架(或force_public=true)"
    assert zh_blockers[1] == "1个近30天活跃入站凭证需吊销(或revoke_inbound=true)"
    assert zh_blockers[2].endswith("需转移或归档(archive_assets=true)")
    assert en_blockers[0].startswith("1 public Bots must be transferred or unpublished first")
    assert en_blockers[1].startswith("1 inbound credentials active in the last 30 days")
    assert en_blockers[2].startswith("6 private assets")

    zh_plan = AssetAdminService.delete_block_remediation("zh-CN")
    en_plan = AssetAdminService.delete_block_remediation("en-US")
    assert zh_plan[0].startswith("公开Bot需先转移给其他用户或下架")
    assert en_plan[0].startswith("Public Bots must be transferred to another user")
    assert len(zh_plan) == len(en_plan) == 3
