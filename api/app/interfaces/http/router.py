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

"""HTTP 路由聚合（按业务域注册）。

本模块只做"路由装配"：把各业务域的路由模块按固定顺序挂到同一个 APIRouter 上。
路由的 URL、方法、依赖与注册顺序在 202611-api-business-layout 迁移前后保持一致。
"""
from fastapi import APIRouter, Depends

from app.interfaces.http.a2a import a2a_inbound_routes
from app.interfaces.http.authz.enforcer import enforce_route_permission
from app.interfaces.http.admin import (
    access_routes,
    admin_content_routes,
    admin_deletion_routes,
    admin_routes,
    admin_skill_routes,
    app_config_routes,
    authz_audit_routes,
    drive_admin_routes,
    email_config_routes,
    identity_provider_routes,
    organization_routes,
    subscription_routes,
    system_settings_routes,
)
from app.interfaces.http.app_config import user_model_routes
from app.interfaces.http.automation import (
    routine_routes,
    scheduled_task_routes,
    task_execution_routes,
    template_task_routes,
    webhook_routes,
)
from app.interfaces.http.bots import bot_routes
from app.interfaces.http.connectors import connector_routes
from app.interfaces.http.desktop_release import desktop_release_routes
from app.interfaces.http.drive import drive_routes
from app.interfaces.http.organization import router as organization_console_routes
from app.interfaces.http.files import file_routes
from app.interfaces.http.identity import (
    account_deletion_routes,
    auth_routes,
    third_party_routes,
)
from app.interfaces.http.knowledge import knowledge_routes
from app.interfaces.http.memory import memory_routes
from app.interfaces.http.projects import project_routes
from app.interfaces.http.sandbox import sandbox_callback_routes
from app.interfaces.http.sessions import (
    chat_routes,
    session_file_routes,
    session_queue_routes,
    session_routes,
    session_shell_routes,
    session_vnc_routes,
    task_routes,
)
from app.interfaces.http.skills import skill_catalog_routes
from app.interfaces.http.status import status_routes
from app.interfaces.http.user_services import user_service_config_routes
from app.interfaces.http.user_subscription import routes as user_subscription_routes
from app.interfaces.http.user_settings import assistant_style_routes


def create_api_routes() -> APIRouter:
    """创建API路由，涵盖整个项目的所有路由管理"""
    # 1.创建APIRouter实例
    # 全局权限校验依赖: 无策略或开关关闭时直接放行, 详见 authz/enforcer.py
    api_router = APIRouter(dependencies=[Depends(enforce_route_permission)])

    # 2.将各个模块添加到api_router中
    api_router.include_router(auth_routes.router)
    api_router.include_router(third_party_routes.router)
    api_router.include_router(account_deletion_routes.router)
    # 超管注销复核: 待注销列表与恢复期撤销
    api_router.include_router(admin_deletion_routes.router)
    api_router.include_router(status_routes.router)
    api_router.include_router(app_config_routes.router)
    # 用户端模型配置: 聊天可用模型目录 + 我的模型
    api_router.include_router(user_model_routes.router)
    # 系统设置模块: 公开品牌/导航 + 超级管理员读写(DB > config.yaml > 代码默认值)
    api_router.include_router(system_settings_routes.router)
    api_router.include_router(system_settings_routes.admin_router)
    api_router.include_router(email_config_routes.admin_router)
    # 第三方登录平台配置(超管;用户侧开关关闭时仍可预配置与排障)
    api_router.include_router(identity_provider_routes.admin_router)
    # 用户自建MCP/A2A服务(普通用户自助域,按owner隔离;管理员配置仍在/admin)
    api_router.include_router(user_service_config_routes.router)
    # 用户设置(设置-个性化): ThxBro 回复语气与人设, 只读写本人
    api_router.include_router(assistant_style_routes.router)
    # Bot 注册表只读目录(U1): 默认 BOT_REGISTRY_MODE=off 时全部404,零影响
    api_router.include_router(bot_routes.router)
    # A2A 入站协议(U5): 独立凭证鉴权, AuthMiddleware白名单放行; 默认 off 时全部404
    api_router.include_router(a2a_inbound_routes.router)
    api_router.include_router(file_routes.router)
    # 会话模块(路由拆分): 原397行session_routes.py按职责拆分为5个子路由,
    # 共享prefix="/sessions"与tags=["会话模块"],路径与原路由完全一致
    api_router.include_router(session_routes.router)        # 会话CRUD与列表SSE
    api_router.include_router(chat_routes.router)           # 聊天SSE流
    api_router.include_router(session_file_routes.router)   # 会话文件读取
    api_router.include_router(session_shell_routes.router)  # Shell输出读取
    api_router.include_router(session_vnc_routes.router)    # VNC WebSocket代理
    api_router.include_router(session_queue_routes.router)  # 排队状态查询与取消(P1-3)
    # Batch 40 / 方向1: 沙箱异步任务完成回调(内部端点, Docker 网络隔离)
    api_router.include_router(sandbox_callback_routes.router)
    # Q4事件触发: 外部系统webhook入口(HMAC签名鉴权, AuthMiddleware白名单放行)
    api_router.include_router(webhook_routes.router)
    # 自动化任务模块: 定时任务/模板任务/执行历史
    api_router.include_router(scheduled_task_routes.router)
    api_router.include_router(template_task_routes.router)
    api_router.include_router(task_execution_routes.router)
    # Q5例程模块: 会话轨迹蒸馏→例程库管理→触发绑定
    api_router.include_router(routine_routes.router)
    # 系统管理模块: 用户管理/MCP&A2A配置管理/权限分配
    api_router.include_router(admin_routes.router)
    # 系统管理-组织/角色/权限: 组织 owner/admin 与平台管理员按权限码访问
    api_router.include_router(organization_routes.router)
    api_router.include_router(organization_console_routes.router)
    api_router.include_router(access_routes.router)
    api_router.include_router(authz_audit_routes.router)
    # 系统管理-订阅计划: SUBSCRIPTION_PLAN_ENABLED=off 时全部404
    api_router.include_router(subscription_routes.router)
    # 用户端套餐积分: CREDITS_USER_SUBSCRIPTION_ENABLED=off 时全部404
    api_router.include_router(user_subscription_routes.router)
    # 管理端内容治理(M3): 用户记忆/技能跨用户总览与处置
    api_router.include_router(admin_content_routes.router)
    api_router.include_router(admin_skill_routes.router)
    # 桌面端版本管理(AV轮): 匿名latest-release升级检查 + 管理端发布管理
    api_router.include_router(desktop_release_routes.router)
    api_router.include_router(desktop_release_routes.admin_router)
    # 项目模块: 项目CRUD + 会话归属调整(把对话移入/移出项目)
    api_router.include_router(project_routes.router)
    # 任务账本: 跨会话只读聚合, TASK_LEDGER_ENABLED=off 时全部404
    api_router.include_router(task_routes.router)
    # 知识库模块: 库CRUD + 文档导入管理 + 检索预览
    api_router.include_router(knowledge_routes.router)
    # 资料库-文件库: 文件夹/文件树; LIBRARY_ENABLED=off 时全部404
    api_router.include_router(drive_routes.router)
    # 资料库外链: 无需登录, 令牌即凭证; 关闭外链开关时全部404
    api_router.include_router(drive_routes.public_router)
    # 系统管理-资料库配额: 仅超管; 文件库关闭时全部404
    api_router.include_router(drive_admin_routes.router)
    # 用户长期记忆模块(轨道三M1/L2): 我的记忆页管理
    api_router.include_router(memory_routes.router)
    # 技能中心(统一技能存储): 列表/版本/安装/收藏/上传/对话提炼
    api_router.include_router(skill_catalog_routes.router)
    # 本地节点连接器(轨道二最小切片): 桌面EXE经WSS接入的协议桥端点
    api_router.include_router(connector_routes.router)

    # 3.返回api路由实例
    return api_router


router = create_api_routes()
