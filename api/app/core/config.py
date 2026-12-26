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

"""进程级配置定义。

从环境变量与 .env 解析 Settings，并提供全局单例访问；不承载运行时业务配置。
"""
import logging
from functools import lru_cache
from typing import Optional

from pydantic import ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# 嵌入服务默认值：装配层环境变量默认与 EmbeddingService 构造默认共用，避免连接串/模型名漂移
DEFAULT_EMBEDDING_OLLAMA_BASE_URL = "http://ollama:11434"
DEFAULT_EMBEDDING_OLLAMA_MODEL = "bge-m3"
DEFAULT_EMBEDDING_DIM = 768


class Settings(BaseSettings):
    """项目后端中控配置信息，从.env或者环境变量中加载数据"""

    # 项目基础配置
    env: str = "development"
    log_level: str = "INFO"
    app_config_filepath: str = "config.yaml"
    # 应用品牌名称(全项目展示名单一事实源, 可通过.env的APP_NAME覆盖)
    app_name: str = "ThxBro"
    # 智能体昵称(对话回复标题行展示, 可通过.env的APP_NICKNAME覆盖)
    app_nickname: str = "ThxBro"
    # 应用创建方名称(系统提示词中的身份来源, 可通过.env的APP_CREATOR覆盖)
    app_creator: str = "ICtrlCV"
    # 高德地图MCP服务key(可选): 仅全新部署种子化amap MCP服务时使用;
    # 未配置则跳过amap种子,避免凭证硬编码进代码仓库
    amap_mcp_key: str = ""
    # 启动时执行Alembic迁移(默认关闭): Compose由api-migrate服务先行迁移,
    # 多副本API进程无需重复执行;仅本地直接运行API时按需通过.env开启
    run_db_migration_on_startup: bool = False

    # 数据库相关配置
    sqlalchemy_database_uri: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/tbdatabase"

    # Redis缓存配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str | None = None

    # 对象存储配置(统一适配层: minio/tencent_cos/aliyun_oss, 私有桶+预签名)
    oss_provider: str = "minio"
    oss_bucket: str = "thxbro"
    # 对象键前缀: {prefix}/{yyyy}/{mm}/{dd}/{file_id}{ext}
    oss_key_prefix: str = "files"
    # 预签名下载URL有效期(秒)
    oss_presign_expires_seconds: int = 3600
    # 单次上传/下载超时(秒)
    oss_upload_timeout_seconds: int = 120
    # 资料库-文件库单文件上传上限(字节), 默认 50MB
    library_max_file_bytes: int = 50 * 1024 * 1024
    # 仅MinIO生效: 首次上传/启动时自动确保桶存在
    oss_auto_create_bucket: bool = True
    # MinIO(S3协议)配置
    oss_endpoint: str = "http://minio:9000"
    # 浏览器可达端点(预签名用); 生产必须配置为实际可访问地址
    oss_public_endpoint: str = "http://localhost:9000"
    oss_access_key: str = "minioadmin"
    oss_secret_key: str = "minioadmin"
    oss_region: str = "us-east-1"
    oss_secure: bool = False
    oss_addressing_style: str = "path"
    # 腾讯云COS配置
    tencent_cos_secret_id: str = ""
    tencent_cos_secret_key: str = ""
    tencent_cos_region: str = ""
    tencent_cos_scheme: str = "https"
    # 阿里云OSS配置
    aliyun_oss_access_key_id: str = ""
    aliyun_oss_access_key_secret: str = ""
    aliyun_oss_endpoint: str = ""

    # JWT认证配置
    # 生产环境必须通过.env的SECRET_KEY覆盖为强随机值(openssl rand -hex 32)
    # _assert_production_secrets()会在env=production时校验默认值未沿用
    secret_key: str = "web-app-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7天(登录不掉线时长)
    refresh_token_expire_hours: int = 24 * 7  # 7天(与access对齐; 前端401即登出, 不依赖刷新换取)

    # 用户自建凭证(MCP headers / A2A auth_config)落库加密
    # provider: local=本地Fernet(默认), kms=外部KMS(需先注册提供方)
    credential_encryption_provider: str = "local"
    # Fernet key(urlsafe base64 32字节); 为空时从 SECRET_KEY 派生
    # 密钥丢失将导致已加密凭证不可恢复, 备份要求见治理文档 §11.7
    credential_encryption_key: str = ""

    # 模型目录(数据库化模型配置)
    # Base URL 默认禁止私网/回环/链路本地地址，防止借模型配置探测内网
    model_allow_private_base_url: bool = False
    # 个人模型数量上限(0=不限制)
    model_personal_max_count: int = 20

    # CORS跨域配置(生产环境必须通过.env的CORS_ALLOWED_ORIGINS显式指定允许的前端域名)
    # 默认*仅用于本地开发;生产留默认值会被_assert_production_secrets()拒绝启动
    cors_allowed_origins: str = "*"

    # 会话终局记忆自动提取(M3可选档,方案R4: 默认关闭+planner轻量档+频控)
    # 开启后会话完成时由planner轻量LLM异步提炼记忆/技能候选(每会话仅一次)
    memory_extraction_enabled: bool = False

    # OIDC单点登录配置(标准OpenID Connect授权码模式)
    # issuer用于发现 {issuer}/.well-known/openid-configuration;
    # 为空表示未启用OIDC(仅手机号密码登录可用,生产启动时告警)。
    # 凭据仅后端可见,生产环境通过.env注入,不得写入仓库。
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    # 请求的scope(空格分隔,openid必填)
    oidc_scopes: str = "openid profile email phone"
    # 默认回调地址(白名单首项/无法识别来源时的兜底)
    oidc_redirect_uri: str = ""
    # 内外网双域名回调白名单(逗号分隔,含协议/域名/端口/路径)
    oidc_redirect_uris: str = ""
    # 公网前端Origin白名单(逗号分隔,含协议);命中时授权/登出使用oidc_public_issuer
    oidc_public_origins: str = ""
    # 公网浏览器可访问的issuer(可选,双域名部署;为空则与oidc_issuer一致)
    oidc_public_issuer: str = ""
    # 登出端点覆盖(可选;为空时取发现文档end_session_endpoint)
    oidc_end_session_endpoint: str = ""
    # 令牌端点客户端认证方式: client_secret_post / client_secret_basic
    oidc_token_auth_method: str = "client_secret_post"
    # 外部调用超时(秒)
    oidc_http_timeout_seconds: float = 15.0
    # 发现文档/JWKS进程内缓存TTL(秒)
    oidc_discovery_cache_ttl_seconds: int = 3600
    oidc_jwks_cache_ttl_seconds: int = 3600
    # exp/iat/nbf校验允许的时钟偏差(秒)
    oidc_clock_skew_seconds: int = 60
    # 登录state在Redis中的TTL(秒),一次性消费
    oidc_state_ttl_seconds: int = 600
    # 用户声明映射(默认值覆盖常见OIDC IdP)
    oidc_claim_username: str = "preferred_username"
    oidc_claim_display_name: str = "name"
    oidc_claim_phone: str = "phone_number"
    oidc_claim_email: str = "email"
    oidc_claim_avatar: str = "picture"
    # 内网豁免开关: true时生产环境允许OIDC_REDIRECT_URI使用http://协议
    # 仅适用于域名与代码仓库均在纯内网、流量不出内网的部署场景;
    # 公网或混合网部署必须保持false(默认),强制https回调
    allow_insecure_sso: bool = False
    # MCP服务级令牌(service_account策略)在Redis中的缓存前缀
    mcp_service_token_cache_prefix: str = "mcp_service_token:"
    # 服务级令牌缓存安全TTL(秒): 取Token expires_in与此值的最小值
    mcp_service_token_cache_max_ttl: int = 7200  # 2小时
    # 服务级令牌临期刷新阈值(秒)
    mcp_service_token_refresh_margin_seconds: int = 600

    # === MCP连接池与韧性(P2) ===
    # 连接池总开关(灰度): True时streamable_http服务经进程级连接注册表复用,
    # False时维持任务级MCPClientManager全量路径(回滚开关)
    mcp_pool_enabled: bool = False
    # 默认单次工具调用超时(秒): 服务级invoke_timeout未配置时生效
    mcp_invoke_timeout_seconds: int = 120
    # 默认单服务并发上限(背压信号量): 服务级max_concurrency未配置时生效
    mcp_max_concurrency: int = 4
    # 连接心跳探活间隔(秒): 周期内无请求则send_ping检测对端存活
    mcp_pool_heartbeat_seconds: int = 15
    # 连接空闲回收TTL(秒): 超时无流量的连接自动关闭,下次调用按需重建
    mcp_pool_idle_ttl_seconds: int = 600
    # 重连退避上限(秒): 1→2→4→...→此值封顶+抖动,防对端故障时连接风暴
    mcp_pool_reconnect_max_backoff_seconds: int = 60
    # 熔断阈值: 单服务连续失败此次数后熔断(快速失败,不再占用任务时间)
    mcp_circuit_failure_threshold: int = 5
    # 熔断后半开探测等待(秒): 到期放行一个探测请求验证服务恢复
    mcp_circuit_recovery_seconds: int = 30
    # 登录失效自愈冷却(秒): 同一连接短窗口内只重建一次,防凭证链断裂时重连风暴
    mcp_auth_heal_cooldown_seconds: int = 30

    # === 用户自建MCP/A2A服务(自助配置) ===
    # 单用户可自建MCP服务数量上限,超限拒绝(防滥用/资源挤占)
    user_service_max_mcp_servers: int = 5
    # 单用户可自建A2A服务数量上限
    user_service_max_a2a_servers: int = 5
    # 单用户个人技能数量上限(与自建MCP/A2A对齐; 归档技能不占额; <=0表示不限制)
    user_max_personal_skills: int = 5
    # 用户自建MCP单次调用超时上限(秒): 不超过平台默认护栏
    user_service_max_invoke_timeout_seconds: int = 300
    # 用户自建MCP单服务并发上限: 不超过平台默认护栏(settings.mcp_max_concurrency)
    user_service_max_concurrency: int = 4

    # 超级管理员手机号(SSO登录时匹配此号码自动赋予ADMIN角色)
    super_admin_phone: str = ""

    # Sandbox配置
    sandbox_address: Optional[str] = None
    sandbox_image: Optional[str] = None
    sandbox_name_prefix: Optional[str] = None
    # 容器内supervisord服务超时(分钟): 传给沙箱容器作为SERVICE_TIMEOUT_MINUTES环境变量
    sandbox_ttl_minutes: Optional[int] = 60
    # 沙箱空闲销毁TTL(秒): 会话结束后沙箱保留时长,超时自动销毁释放资源。
    # TTL内续接会话可复用沙箱(_cancel_sandbox_ttl取消延迟销毁任务)。
    # 与sandbox_ttl_minutes区分:后者为容器内服务超时(分钟),本项为中控侧空闲销毁(秒)。
    # 默认2小时(7200秒),可通过.env的SANDBOX_IDLE_TTL_SECONDS覆盖。
    sandbox_idle_ttl_seconds: int = 7200
    # 沙箱异步任务回调端点(沙箱 → API 方向, Docker 网络内通信)
    sandbox_callback_url: str = "http://api:8000/api/internal/sandbox/callback"
    # 沙箱回调模式开关(True 时优先沙箱侧执行+回调, False 时降级 asyncio.Task 轮询)
    p11_sandbox_callback_enabled: bool = True

    # === 文件交付链路(P1-P5, 文件交付链路优化方案.md) ===
    # 异步同步开关: 开启后文件同步移出任务收尾路径,done不再等待上传;
    # 关闭时保持既有同步路径(灰度/回滚开关)
    file_sync_async_enabled: bool = True
    # OSS同步失败退避间隔(秒,逗号分隔): 依序重试,总窗口须远小于沙箱销毁TTL
    file_sync_backoff_seconds: str = "60,300,900"
    # 崩溃恢复扫描周期(秒): Reconciler重建SYNCING/PENDING文件的同步队列
    file_sync_reconcile_interval_seconds: int = 300
    # 熔断阈值: 滑动窗口5分钟内连续失败N次则熔断(跳过上传直接PENDING)
    file_sync_circuit_failure_threshold: int = 10
    # 熔断后半开探活周期(秒): 探测OSS端点恢复即闭合熔断并触发补传
    file_sync_circuit_probe_interval_seconds: int = 60
    # 沙箱销毁守卫等待上限(秒): 销毁前对未同步文件做最后一轮强制同步的时限
    file_sync_finalize_timeout_seconds: int = 90
    # Compose项目名(compose自动注入),用于推导网络等按项目命名的资源
    compose_project_name: Optional[str] = None
    # 沙箱容器加入的Docker网络: 留空时按 {COMPOSE_PROJECT_NAME}-network 自动推导
    sandbox_network: Optional[str] = None
    sandbox_chrome_args: Optional[str] = ""
    sandbox_https_proxy: Optional[str] = None
    sandbox_http_proxy: Optional[str] = None
    sandbox_no_proxy: Optional[str] = None

    # === 沙箱安全纵深(S2) ===
    # API令牌认证: 创建沙箱时注入唯一SANDBOX_API_TOKEN并写入容器标签,
    # DockerSandbox携带X-Sandbox-Token访问;多用户场景下仅属主API可访问该沙箱
    sandbox_api_token_enabled: bool = True
    # VNC密码认证: 默认关闭(兼容前端noVNC免密直连),生产前端支持密码后启用
    sandbox_vnc_password_enabled: bool = False
    # 容器安全加固选项(逗号分隔,空=不启用): 如 "no-new-privileges:true"
    # 注意: 启用no-new-privileges会使沙箱内sudo失效(file服务sudo路径依赖),按需评估
    sandbox_security_opt: Optional[str] = None
    # 容器能力白名单(逗号分隔,空=不启用): 如 "CHOWN,DAC_OVERRIDE,SETUID,SETGID"
    sandbox_cap_add: Optional[str] = None
    # 容器能力黑名单(逗号分隔,空=不启用): 如 "ALL"(需配合cap_add白名单)
    sandbox_cap_drop: Optional[str] = None

    # === 沙箱资源配额(S2.4配置化) ===
    sandbox_mem_limit: str = "2g"
    sandbox_memswap_limit: str = "2g"
    sandbox_cpu_quota: int = 200000
    sandbox_cpu_period: int = 100000
    # pids上限: 512(实测稳态~21,但启动瞬间chromium全家+Python预热并发fork峰值可超200,
    # 超限触发内核杀进程导致uvicorn启动即SIGINT崩溃循环;512兼顾密度与安全)
    sandbox_pids_limit: int = 512

    # === 沙箱规格分级(T3.2, 1000人并发方案) ===
    # small档: 轻任务(纯shell/文件处理)专用,密度×4(64G宿主50→200沙箱);
    # chromium浏览器任务仍走standard档(启动fork峰值与内存需2G/512pids保障,
    # pids校准方法论见S2.4事故记录,small档256pids为shell稳态~21的12倍冗余)
    sandbox_profile_small_mem_limit: str = "512m"
    sandbox_profile_small_memswap_limit: str = "512m"
    sandbox_profile_small_cpu_quota: int = 100000   # 1核
    sandbox_profile_small_pids_limit: int = 256
    # 规格路由: standard(默认,零行为变化)|small(全局small档,灰度验证用)
    # 注:auto按任务类型路由需任务上下文注入,列入后续迭代
    sandbox_profile_routing: str = "standard"

    # 沙箱预热池配置: 预创建待命沙箱,消除并发会话冷启动延迟
    # 开发环境默认关闭,生产环境通过.env的SANDBOX_POOL_ENABLED=true启用
    sandbox_pool_enabled: bool = False
    sandbox_pool_min_size: int = 5           # 最小预热数量,平衡资源占用与冷启动避免
    sandbox_pool_max_size: int = 20          # 最大预热数量,给足扩展空间
    sandbox_pool_max_idle_seconds: int = 1800  # 预热沙箱最大空闲时长(秒),30分钟减少回收频率
    # 无主预热池容器回收年龄下限(秒): 启动时清理"超龄且无任何会话引用"的running沙箱,
    # 兜底SIGKILL/关闭竞态导致的池成员泄漏。实际生效值取
    # max(本值, 3×sandbox_pool_max_idle_seconds)——池成员存活上限约为
    # max_idle(空闲阈值)+max(max_idle/2,60s)(回收周期)≈1.5×max_idle,
    # 取3倍留出抗事件循环饥饿的余量,确保不会误删其他worker/副本正在待命的池成员。
    sandbox_pool_orphan_min_age_seconds: int = 5400

    # 沙箱创建并发控制: 信号量限制同时创建沙箱数量,防止惊群效应导致CPU争抢
    sandbox_create_max_concurrency: int = 3

    # 沙箱Supervisor状态检查自适应重试配置
    # 连接拒绝(沙箱未启动)使用短间隔快速重试; 读超时(CPU过载)使用指数退避给予恢复时间
    sandbox_status_max_retries: int = 40
    sandbox_status_base_interval: float = 1.5   # 基础重试间隔(秒)
    sandbox_status_max_interval: float = 8.0    # 指数退避上限(秒)
    sandbox_status_connect_timeout: float = 5.0 # 连接超时(秒)
    sandbox_status_read_timeout: float = 10.0   # 读取超时(秒)

    # 沙箱休眠配置(默认关闭) — 二级TTL防OOM,空闲沙箱先休眠释放CPU,超时再销毁释放内存
    sandbox_hibernate_enabled: bool = False
    sandbox_hibernate_ttl_seconds: int = 7200   # 一级TTL: 2h后休眠(释放CPU)
    sandbox_destroy_ttl_seconds: int = 14400    # 二级TTL: 4h后销毁(释放内存)

    # 沙箱孤儿容器清理配置(防止崩溃容器堆积导致Docker daemon不稳定)
    sandbox_cleanup_max_age_seconds: int = 3600   # 周期清理仅清理超过1小时的孤儿容器
    sandbox_cleanup_dry_run: bool = False          # 预演模式(只列举不删除)

    # 僵尸会话恢复配置(防止后台任务异常终止导致会话永久卡在RUNNING/PENDING)
    zombie_session_recovery_enabled: bool = True       # 是否启用僵尸会话恢复
    zombie_session_recovery_interval: int = 120        # 检测间隔(秒),默认2分钟
    zombie_session_stale_threshold: int = 600          # 会话超时阈值(秒),默认10分钟

    # 任务无事件硬超时(秒)(T0.4配置化,原agent_service模块级常量300s)
    # 连续N秒无事件产出则认为任务卡死,取消任务并向前端发送ErrorEvent。
    # 300秒覆盖ensure_sandbox自适应重试的极端场景(40次重试+指数退避,
    # 高并发下supervisor启动可能需2~4分钟);勿低于该场景耗时,否则启动期误判。
    task_no_event_timeout_seconds: int = 300

    # === P1-3 排队执行(默认关闭, 由 QUEUED_EXECUTION_ENABLED 总开关控制) ===
    # 会话已有活跃轮次时, 新用户消息持久化入队, 当前轮结束后按 FIFO 自动执行。
    # 上限口径为"活跃行数"(queued|claimed|running)。
    queue_max_per_session: int = 3
    queue_max_per_user: int = 10
    queue_max_total: int = 200
    queue_item_ttl_seconds: int = 1800       # 排队超时; 超期置 expired 并提示用户
    queue_dispatch_interval_seconds: int = 10  # 后台派发扫描间隔
    queue_dispatch_batch: int = 50             # 单次扫描会话数
    queue_claim_lease_seconds: int = 60        # claim 租约(仅覆盖"取得执行权到开始本轮")
    queue_max_attempts: int = 3                # 派发最大尝试次数
    queue_retention_days: int = 7              # 终态行保留天数

    # === P1-4 会话锁加固(SESSION_LOCK_HARDENED=on 时生效) ===
    # 锁TTL(秒): 默认与现状一致(300s)。加固开启后由续期任务按 ttl/3 续期，
    # 关闭时该配置不生效(仍固定300s)，保证关闭态与改动前逐字节一致。
    session_lock_ttl_seconds: int = 300

    # === SSE会话列表并发优化(T1, 1000人并发方案) ===
    # 订阅多路复用开关(T1.1): True时SSE列表订阅走进程级单连接psubscribe分发,
    # 连接数与用户数解耦;False时回退每用户直连pubsub(旧路径,保留灰度回滚)
    session_stream_multiplex_enabled: bool = True
    # 会话列表Redis缓存开关(T1.2): 命中时SSE/REST列表不查DB;失效入口在变更通知点
    session_list_cache_enabled: bool = True
    session_list_cache_ttl_seconds: int = 30
    # SSE列表兜底轮询间隔(秒)(T1.4):
    # fallback=正常路径周期兜底(Pub/Sub事件驱动为主,30s仅补偿消息丢失)
    # polling=纯轮询降级路径(Pub/Sub整体异常时,5s保证变更及时可见)
    session_stream_fallback_interval_seconds: int = 30
    session_stream_polling_interval_seconds: int = 5

    # 会话事件行表读开关(T2.1): True时get_events_after走session_events表游标增量读
    # (仅传输新增行,消除jsonb整列IO);False或行表无记录时回退jsonb路径(迁移安全网)
    session_events_table_read_enabled: bool = True

    # LLM跨worker分布式信号量开关(T5.1): True时LLM并发限制由Redis ZSet全局计数
    # (12 worker共享config.yaml的max_concurrency预算,对齐上游真实RPM配额);
    # False回退进程内asyncio.Semaphore(旧语义: 每实例独立限流)。
    # Redis异常时自动降级进程内限流,不影响该开关取值。
    llm_distributed_semaphore_enabled: bool = True

    # 沙箱调度后端模式: standalone(单机,默认)/swarm(多宿主,Docker Swarm)
    sandbox_scheduler_mode: str = "standalone"
    # Swarm模式专用配置(standalone模式忽略)
    sandbox_swarm_network: Optional[str] = None          # overlay网络名(如web-app-overlay)
    sandbox_swarm_placement_constraints: Optional[list] = None     # 调度约束(如["node.role==worker"])
    sandbox_swarm_task_ready_timeout: int = 60            # 等待task进入running的超时(秒)

    @property
    def oidc_redirect_uri_list(self) -> list[str]:
        """OIDC回调地址白名单列表(去重保序,oidc_redirect_uri恒为首个/默认)

        单域名部署仅含oidc_redirect_uri一项;双域名部署为
        [内网回调, 公网回调, ...], 首项作为无法识别来源时的兜底。
        """
        uris: list[str] = []
        for uri in [self.oidc_redirect_uri, *(self.oidc_redirect_uris.split(","))]:
            uri = uri.strip()
            if uri and uri not in uris:
                uris.append(uri)
        return uris

    @property
    def oidc_public_origin_list(self) -> list[str]:
        """公网前端Origin列表(去空白/去尾斜杠,如 https://app.example.com)"""
        return [o.strip().rstrip("/") for o in self.oidc_public_origins.split(",") if o.strip()]

    @property
    def is_oidc_configured(self) -> bool:
        """OIDC是否完成最小可用配置(issuer/客户端凭据/回调地址均非空)"""
        return bool(
            self.oidc_issuer.strip()
            and self.oidc_client_id.strip()
            and self.oidc_client_secret
            and self.oidc_redirect_uri_list
        )

    @field_validator("oidc_token_auth_method", mode="before")
    @classmethod
    def _validate_oidc_token_auth_method(cls, v):
        """令牌端点客户端认证方式非法值回落 client_secret_post

        Args:
            v: 环境变量原始值

        Returns:
            合法认证方式(client_secret_post/client_secret_basic)
        """
        method = str(v or "").strip().lower()
        if method in {"client_secret_post", "client_secret_basic"}:
            return method
        if method:
            logger.warning(f"invalid OIDC_TOKEN_AUTH_METHOD={v!r}, fallback to client_secret_post")
        return "client_secret_post"

    @field_validator("oss_provider", mode="before")
    @classmethod
    def _validate_oss_provider(cls, v):
        """对象存储后端非法值直接拒绝启动

        Args:
            v: 环境变量原始值

        Returns:
            合法 provider(minio/tencent_cos/aliyun_oss)

        Raises:
            ValueError: provider 不在支持列表
        """
        provider = str(v or "minio").strip().lower()
        allowed = {"minio", "tencent_cos", "aliyun_oss"}
        if provider not in allowed:
            raise ValueError(
                f"OSS_PROVIDER={v!r} 不受支持, 合法值: {', '.join(sorted(allowed))}"
            )
        return provider

    @field_validator("oss_addressing_style", mode="before")
    @classmethod
    def _validate_oss_addressing_style(cls, v):
        """S3 寻址风格非法值回落 path

        Args:
            v: 环境变量原始值

        Returns:
            path 或 virtual
        """
        style = str(v or "path").strip().lower()
        if style in {"path", "virtual"}:
            return style
        if style:
            logger.warning(f"invalid OSS_ADDRESSING_STYLE={v!r}, fallback to path")
        return "path"

    @field_validator(
        "queue_max_per_session", "queue_max_per_user", "queue_max_total",
        "queue_item_ttl_seconds", "queue_dispatch_interval_seconds",
        "queue_dispatch_batch", "queue_claim_lease_seconds",
        "queue_max_attempts", "queue_retention_days",
        "session_lock_ttl_seconds",
        mode="before",
    )
    @classmethod
    def _positive_int_fallback(cls, v, info: ValidationInfo):
        """排队/会话锁配置非法值回落默认(P1-3/P1-4)

        非法字符串/0/负数会导致启动失败或退化为"永不派发/立即过期/立即丢锁",
        统一回落默认并告警, 保证运维误配不改变可用性。
        """
        default = cls.model_fields[info.field_name].default
        if v is None or (isinstance(v, str) and v.strip() == ""):
            return default
        try:
            parsed = int(v)
        except (TypeError, ValueError):
            logger.warning(f"invalid {info.field_name}={v!r}, fallback to {default}")
            return default
        if parsed < 1:
            logger.warning(f"invalid {info.field_name}={parsed}, fallback to {default}")
            return default
        return parsed

    @field_validator("sandbox_swarm_placement_constraints", mode="before")
    @classmethod
    def _empty_str_to_none(cls, v):
        """空字符串转为None(.env中未设置值时为空串,pydantic无法解析为list)"""
        if v is None or (isinstance(v, str) and v.strip() == ""):
            return None
        return v

    @model_validator(mode="after")
    def _derive_sandbox_network(self) -> "Settings":
        """SANDBOX_NETWORK留空时按Compose项目名自动推导网络名

        compose网络名取自 ${COMPOSE_PROJECT_NAME}-network,且compose会把
        COMPOSE_PROJECT_NAME注入容器环境;此处按同一规则推导,项目改名后
        无需手工同步 SANDBOX_NETWORK,避免沙箱加入错误网络而无法与API通信。
        - 显式配置(SANDBOX_NETWORK非空): 以显式值为准
        - 非Compose场景(无COMPOSE_PROJECT_NAME): 保持None,沿用Docker默认网络
        """
        project_name = (self.compose_project_name or "").strip()
        if not (self.sandbox_network or "").strip() and project_name:
            self.sandbox_network = f"{project_name}-network"
        return self

    @model_validator(mode="after")
    def _assert_production_secrets(self) -> "Settings":
        """生产环境敏感配置启动校验: 拒绝沿用开发默认值或不完整配置部署

        防止运维误将开发默认值带入生产环境导致凭据泄漏/JWT可伪造/CORS全开等严重风险。
        校验项:
        - SECRET_KEY 不得为代码内置默认值(必须通过.env覆盖为强随机值)
        - CORS_ALLOWED_ORIGINS 不得为*(生产必须显式指定前端域名,逗号分隔)
        - OIDC 未配置时仅告警(允许纯手机号密码登录部署)
        - OIDC 部分配置视为错误: issuer/client_id/client_secret/redirect 缺一不可
        - OIDC_ISSUER 与回调地址必须使用https(纯内网可通过ALLOW_INSECURE_SSO=true豁免)

        校验失败抛出ValueError中断应用启动,强制运维修正.env。
        """
        if self.env != "production":
            return self

        failures: list[str] = []

        if self.secret_key == "web-app-secret-key-change-in-production":
            failures.append(
                "SECRET_KEY 仍为代码内置默认值,生产环境必须通过.env覆盖为 "
                "openssl rand -hex 32 生成的强随机值"
            )

        if self.cors_allowed_origins == "*":
            failures.append(
                "CORS_ALLOWED_ORIGINS 为 *,生产环境必须通过.env显式指定允许的前端域名"
                "(逗号分隔,如 https://your-domain.com)"
            )

        oidc_partial = any([
            self.oidc_issuer.strip(),
            self.oidc_client_id.strip(),
            self.oidc_client_secret,
            self.oidc_redirect_uri_list,
        ])
        if not oidc_partial:
            logger.warning(
                "OIDC not configured (OIDC_ISSUER is empty); only phone/password login is available in production"
            )
        elif not self.is_oidc_configured:
            missing: list[str] = []
            if not self.oidc_issuer.strip():
                missing.append("OIDC_ISSUER")
            if not self.oidc_client_id.strip():
                missing.append("OIDC_CLIENT_ID")
            if not self.oidc_client_secret:
                missing.append("OIDC_CLIENT_SECRET")
            if not self.oidc_redirect_uri_list:
                missing.append("OIDC_REDIRECT_URI")
            failures.append(
                "OIDC 配置不完整,缺少: " + ", ".join(missing)
            )
        else:
            if not (
                self.oidc_issuer.startswith("https://")
                or (self.allow_insecure_sso and self.oidc_issuer.startswith("http://"))
            ):
                failures.append(
                    "OIDC_ISSUER 必须使用 https:// 协议"
                    "(纯内网部署可通过.env设置ALLOW_INSECURE_SSO=true豁免)"
                )

            if self.allow_insecure_sso:
                # 内网豁免: 纯内网部署(域名与仓库均在内网)显式声明后允许http回调;
                # 内外网双域名部署(内网http+公网https)同样依赖此豁免放行内网http回调
                logger.warning(
                    "ALLOW_INSECURE_SSO=true: production https validation for OIDC_REDIRECT_URI(S) is waived,"
                    "for internal callback addresses only; public callbacks must still use https"
                )
            else:
                insecure_uris = [
                    uri for uri in self.oidc_redirect_uri_list
                    if uri and not uri.startswith("https://")
                ]
                if insecure_uris:
                    failures.append(
                        f"OIDC_REDIRECT_URI({','.join(insecure_uris)})必须使用 https:// 协议,"
                        f"生产环境授权码与token交换需全站加密防中间人"
                        f"(纯内网部署可通过.env设置ALLOW_INSECURE_SSO=true豁免)"
                    )

        if self.oss_presign_expires_seconds < 1:
            failures.append("OSS_PRESIGN_EXPIRES_SECONDS 必须大于 0")

        if self.oss_provider == "minio":
            if not self.oss_endpoint.strip() or not self.oss_access_key or not self.oss_secret_key:
                failures.append(
                    "OSS_PROVIDER=minio 需配置 OSS_ENDPOINT / OSS_ACCESS_KEY / OSS_SECRET_KEY"
                )
            if self.oss_access_key == "minioadmin" and self.oss_secret_key == "minioadmin":
                failures.append("MinIO 默认凭据 minioadmin/minioadmin 不得用于生产")
            if not self.oss_public_endpoint.strip():
                failures.append(
                    "OSS_PROVIDER=minio 需配置 OSS_PUBLIC_ENDPOINT(浏览器可达地址,用于预签名)"
                )
        elif self.oss_provider == "tencent_cos":
            missing = [
                name for name, value in {
                    "TENCENT_COS_SECRET_ID": self.tencent_cos_secret_id,
                    "TENCENT_COS_SECRET_KEY": self.tencent_cos_secret_key,
                    "TENCENT_COS_REGION": self.tencent_cos_region,
                    "OSS_BUCKET": self.oss_bucket,
                }.items() if not value
            ]
            if missing:
                failures.append("腾讯COS配置不完整, 缺少: " + ", ".join(missing))
        else:
            missing = [
                name for name, value in {
                    "ALIYUN_OSS_ACCESS_KEY_ID": self.aliyun_oss_access_key_id,
                    "ALIYUN_OSS_ACCESS_KEY_SECRET": self.aliyun_oss_access_key_secret,
                    "ALIYUN_OSS_ENDPOINT": self.aliyun_oss_endpoint,
                    "OSS_BUCKET": self.oss_bucket,
                }.items() if not value
            ]
            if missing:
                failures.append("阿里云OSS配置不完整, 缺少: " + ", ".join(missing))

        if failures:
            raise ValueError(
                "[生产环境配置校验失败] 以下敏感配置仍为开发默认值或不符合生产要求:\n  - "
                + "\n  - ".join(failures)
                + "\n请修正 .env 后重新启动应用"
            )

        return self

    # 单用户并发会话上限(防恶意用户耗尽资源)
    # 限制每用户同时活跃(PENDING/RUNNING/WAITING)的会话数,COMPLETED会话不计入。
    # 创建会话时检查,超限返回TooManyRequestsError(429)。
    # 默认10个: 平衡正常用户多任务并行需求与资源保护。
    max_active_sessions_per_user: int = 10

    # ==================== U5 A2A 入站防护 ====================
    # 请求体上限(字节)：入站 message/send 与 tasks/get 共用
    a2a_inbound_max_body_bytes: int = 65536
    # 单 Bot 活跃任务上限(queued/running)；超出返回 429 A2A_BOT_OVERLOADED
    a2a_inbound_max_concurrent_tasks: int = 4
    # 单客户端每分钟提交上限；超出返回 429 A2A_RATE_LIMITED
    a2a_inbound_rate_limit_per_minute: int = 60
    # 单任务执行超时(秒)；超时后停止会话并置为 timed_out
    a2a_inbound_task_timeout_seconds: int = 300
    # 终态任务保留天数；过期由启动清理与提交时机会式清理
    a2a_inbound_task_retention_days: int = 7
    # HMAC 时间戳允许偏差(秒)：防重放窗口
    a2a_inbound_hmac_window_seconds: int = 300
    # U6 执行租约(秒)：执行期按 lease/3 心跳续租，过期可被其他副本接管
    a2a_inbound_lease_seconds: int = 30
    # 租约接管扫描间隔(秒)：只扫描租约过期的 running 与遗留 queued
    a2a_inbound_lease_reconcile_seconds: int = 10
    # Redis 不可用时的进程内兜底限流(每分钟/客户端)；可比 Redis 层宽松，
    # 但必须有上限（多副本下为近似限流）
    a2a_inbound_fallback_rate_limit_per_minute: int = 120
    # U7 入站 Redis 操作端到端总预算(秒)：INCR+EXPIRE 共用一个 deadline，
    # 超预算立即降级本地兜底。redis-py 连接超时 10s 且自带重试，单次依赖故障
    # 可把请求线程拖住数十秒；预算把入站路径的依赖等待收敛为常量。
    a2a_inbound_redis_budget_seconds: float = 0.8

    # ==================== U7 Bot 预算（token + 成本） ====================
    # 总开关：默认关闭（纪律：新能力默认 off，灰度后再开）
    bot_budget_enabled: bool = False
    # observe=只告警/metrics；enforce=命中硬上限真实中断
    bot_budget_mode: str = "observe"
    # enforce 稳定分桶比例：按会话id哈希取桶，0=全量observe，100=全量enforce
    bot_budget_enforce_ratio: int = 0
    # 会话软阈值比例（达到上限的该比例即告警，不中断）
    bot_budget_soft_ratio: float = 0.75
    # 单次（每轮用户消息）硬上限：token 数与成本（0=不限额）
    bot_budget_turn_tokens: int = 0
    bot_budget_turn_cost: float = 0.0
    # 会话累计软阈值（0=不限额）
    bot_budget_session_tokens: int = 0
    bot_budget_session_cost: float = 0.0
    # 模型单价（每 1K token）；两项均 0 = 成本未配置，只按 token 计量
    bot_budget_input_price_per_1k: float = 0.0
    bot_budget_output_price_per_1k: float = 0.0

    # 使用pydantic v2的写法来完成环境变量信息的告知
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """获取当前陆项目的配置信息，并对内容进行缓存，避免重复读取"""
    settings = Settings()
    return settings
