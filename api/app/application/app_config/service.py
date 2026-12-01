#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""应用配置应用服务

读写 LLM/Agent/MCP/A2A 配置、测试模型连通性，并在配置变更后通知运行时缓存失效。
"""
import asyncio
import logging
import time
import uuid
from typing import Callable, Dict, List, Literal, Optional

from app.application.errors.exceptions import NotFoundError, ServerRequestsError
from app.domain.app_config.models.app_config import (
    AppConfig, LLMConfig, AgentConfig, MCPConfig, A2AConfig, A2AServerConfig, AuthConfig, infer_image_support,
    ListMCPServerItem, ListA2AServerItem, LLMConnectionTestResult,
)
from app.domain.app_config.repositories.app_config_repository import AppConfigRepository
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.tools.a2a import A2AClientManager
from app.domain.agents.tools.mcp import MCPClientManager
from app.domain.ports.llm.exceptions import NonRetryableLLMError, RetryableLLMError
from app.domain.ports.runtime.providers import create_llm
from app.domain.agents.tools.a2a_card_cache import invalidate_agent_cards
from app.domain.ports.runtime.providers import bump_mcp_runtime_version
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from app.core.i18n import localized

logger = logging.getLogger(__name__)

# LLM连通性测试: 探活调用超时时间(秒)与最大生成token数(最小请求,快速验证鉴权/地址/模型)
_LLM_PROBE_TIMEOUT_SECONDS = 15
_LLM_PROBE_MAX_TOKENS = 16


class AppConfigService:
    """应用配置服务"""

    def __init__(
            self,
            app_config_repository: AppConfigRepository,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """构造函数，完成应用配置服务的初始化

        Args:
            app_config_repository: 文件配置仓库(LLM/Agent配置仍存文件)
            uow_factory: UoW工厂(MCP/A2A配置从DB读写,必填)
            prompt_cache: 全局缓存(A2A配置变更后失效Agent Card)
        """
        self.app_config_repository = app_config_repository
        self._uow_factory = uow_factory
        self._prompt_cache = prompt_cache

    async def _load_app_config(self) -> AppConfig:
        """加载获取所有的应用配置"""
        return self.app_config_repository.load()

    async def get_llm_config(self) -> LLMConfig:
        """获取LLM提供商配置"""
        app_config = await self._load_app_config()
        return app_config.llm_config

    async def update_llm_config(self, llm_config: LLMConfig) -> LLMConfig:
        """根据传递的llm_config更新语言模型提供商配置

        Args:
            llm_config: LLM 配置
        """
        # 1.获取应用配置
        app_config = await self._load_app_config()
        previous_config = app_config.llm_config

        # 2.判断api_key是否为空(为空时保留旧值,避免误清空已保存的密钥)
        if not llm_config.api_key.strip():
            llm_config.api_key = previous_config.api_key

        # 3.多模态能力三态配置(supports_image_input=auto/true/false):
        # - auto: 原样保留,最终能力在LLM构造时按注册表推断(切换模型自动适配,零维护)
        # - 显式true/false: 用户对多模态能力的显式断言,永远尊重(注册表未收录的新模型用);
        #   与推断冲突时仅在LLM构造期告警,不做强制改写(运维最终决定权)
        # 旧版此处按model_name变化强制重算,现改为意图保留: 前端三态表单走auto时
        # 不会再产生"true残留"污染(UI回显原值auto),显式值即用户意图,交由告警提示误配
        if (isinstance(llm_config.supports_image_input, bool)
                and llm_config.supports_image_input
                != infer_image_support(llm_config.model_name)):
            logger.info(
                f"supports_image_input is explicitly declared as {llm_config.supports_image_input},"
                f" inconsistent with model {llm_config.model_name} registry inference, explicit declaration takes precedence"
            )

        # 4.调用函数更新app_config,并同步派生LLM配置凭据后落盘
        app_config.llm_config = llm_config
        self._sync_derived_llm_credentials(app_config, previous_config)
        self.app_config_repository.save(app_config)

        return app_config.llm_config

    async def get_derived_llm_configs(self) -> Dict[str, Optional[LLMConfig]]:
        """获取派生LLM配置(规划/视觉兜底),未配置的键值为None"""
        app_config = await self._load_app_config()
        return {
            "planner": app_config.planner_llm_config,
            "multimodal": app_config.multimodal_llm_config,
            "fast": app_config.fast_llm_config,
        }

    async def update_derived_llm_config(
            self, kind: Literal["planner", "multimodal", "fast"], llm_config: Optional[LLMConfig]
    ) -> Optional[LLMConfig]:
        """更新派生LLM配置(kind=planner规划专用/multimodal视觉兜底专用/fast轻量任务快档)

        - config=None: 清除该派生配置(规划回退主LLM;视觉回退自动派生/不可用;快档回退planner/主LLM)
        - api_key为空: 沿用既有派生密钥,无则继承主LLM密钥(同供应商复用场景)

        Args:
            kind: 类别
            llm_config: LLM 配置
        """
        if kind not in ("planner", "multimodal", "fast"):
            raise ServerRequestsError(localized("Unknown derived LLM configuration type: {kind}", kind=kind))
        app_config = await self._load_app_config()
        current = getattr(app_config, f"{kind}_llm_config", None)
        if llm_config is not None and not llm_config.api_key.strip():
            llm_config.api_key = current.api_key if current else app_config.llm_config.api_key
        setattr(app_config, f"{kind}_llm_config", llm_config)
        self.app_config_repository.save(app_config)
        return getattr(app_config, f"{kind}_llm_config")

    @staticmethod
    def _sync_derived_llm_credentials(app_config: AppConfig, previous_config: LLMConfig) -> None:
        """同步派生LLM配置(planner_llm_config/multimodal_llm_config)跟随主配置变更

        同步规则:
        - 同提供商(base_url一致): 仅凭据跟随主配置更新,行为参数保持独立
        - 跨提供商切换(主base_url变化且派生仍指向旧提供商): 派生配置整体迁移到
          新提供商(base_url/model_name/api_key/多模态能力重算),轻量化差异化参数
          (temperature/max_tokens/context_window/thinking_mode/max_concurrency)保留,
          实现"切换供应商=全家桶切换"的一键回退语义(多模态GLM↔纯文本DeepSeek互切)

        根因: planner_llm_config持有独立api_key,主配置更换密钥后规划阶段仍使用旧密钥,
        导致会话在规划阶段即失败(401鉴权错误),且报错难以定位到密钥未同步。
        """
        new_config = app_config.llm_config
        old_url = str(previous_config.base_url).rstrip("/")
        new_url = str(new_config.base_url).rstrip("/")
        provider_changed = new_url != old_url
        for derived_config in (app_config.planner_llm_config, app_config.multimodal_llm_config, app_config.fast_llm_config):
            if not derived_config:
                continue
            derived_url = str(derived_config.base_url).rstrip("/")
            if derived_url not in (old_url, new_url):
                continue  # 指向第三方提供商的派生配置不受主配置影响
            derived_config.api_key = new_config.api_key
            if provider_changed and derived_url == old_url:
                # 跨提供商迁移: 模型与地址跟随主配置,差异化参数保留。
                # supports_image_input不迁移: 派生配置保持自身三态原值
                # (显式false的文本角色配置如planner不受主配置多模态能力影响;
                # auto则随自身新model_name在LLM构造期重新推断)
                derived_config.base_url = new_config.base_url
                derived_config.model_name = new_config.model_name

    async def test_llm_connection(self, llm_config: LLMConfig) -> LLMConnectionTestResult:
        """测试LLM配置连通性(最小探活调用,不写库)

        api_key为空时自动回退使用已保存密钥,支持"录入新Key先测试再保存"的流程;
        探活请求限制max_tokens并关闭重试(单次快速失败),按异常类型返回可定位的原因。

        Args:
            llm_config: LLM 配置
        """
        # 1.api_key为空时回退已保存密钥(与update_llm_config语义一致)
        probe_config = llm_config.model_copy(deep=True)
        if not probe_config.api_key.strip():
            app_config = await self._load_app_config()
            probe_config.api_key = app_config.llm_config.api_key
        if not probe_config.api_key.strip():
            return LLMConnectionTestResult(success=False, message="尚未配置API Key,请先录入密钥")

        # 2.构建探活专用LLM实例(最小token+单次尝试,快速验证鉴权/地址/模型可用性)
        probe_config.max_tokens = min(probe_config.max_tokens, _LLM_PROBE_MAX_TOKENS)
        probe_config.max_retries = 1
        probe_config.max_concurrency = 0

        # 3.发起探活调用并按异常类型归类失败原因
        start = time.monotonic()
        try:
            llm = create_llm(probe_config)
            await asyncio.wait_for(
                llm.invoke(messages=[{"role": "user", "content": "ping"}]),
                timeout=_LLM_PROBE_TIMEOUT_SECONDS,
            )
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMConnectionTestResult(
                success=True,
                message=f"连接成功,模型响应正常(耗时{latency_ms}ms)",
                latency_ms=latency_ms,
            )
        except asyncio.TimeoutError:
            return LLMConnectionTestResult(
                success=False,
                message=f"连接超时(超过{_LLM_PROBE_TIMEOUT_SECONDS}秒),请检查Base URL与网络连通性",
            )
        except NonRetryableLLMError as e:
            return LLMConnectionTestResult(success=False, message=self._explain_llm_rejection(e))
        except RetryableLLMError as e:
            return LLMConnectionTestResult(
                success=False,
                message=f"LLM服务暂时不可用(HTTP {e.status_code}),请稍后重试",
            )
        except Exception as e:
            logger.warning(f"LLM connectivity test error: {str(e)}")
            return LLMConnectionTestResult(success=False, message=f"连接失败:{str(e)}")

    @staticmethod
    def _explain_llm_rejection(error: NonRetryableLLMError) -> str:
        """将不可重试的LLM拒绝响应转换为可定位的原因说明"""
        status_code = error.status_code
        if status_code in (401, 403):
            return f"API Key无效或未授权(HTTP {status_code}),请核实密钥是否正确"
        if status_code == 404:
            return "模型不存在或Base URL错误(HTTP 404),请核实model_name与Base URL"
        return f"请求被LLM服务拒绝(HTTP {status_code}):{str(error)}"

    async def get_agent_config(self) -> AgentConfig:
        """获取Agent通用配置"""
        app_config = await self._load_app_config()
        return app_config.agent_config

    async def update_agent_config(self, agent_config: AgentConfig) -> AgentConfig:
        """根据传递的agent_config更新Agent通用配置

        Args:
            agent_config: 智能体配置
        """
        # 1.获取应用配置
        app_config = await self._load_app_config()

        # 2.调用函数更新app_config
        app_config.agent_config = agent_config
        self.app_config_repository.save(app_config)

        return app_config.agent_config

    async def get_auth_config(self) -> AuthConfig:
        """获取登录方式配置(SSO/手机号密码开关)"""
        app_config = await self._load_app_config()
        return app_config.auth_config

    async def update_auth_config(self, auth_config: AuthConfig) -> AuthConfig:
        """更新登录方式配置(模型校验保证至少启用一种登录方式)

        Args:
            auth_config: 认证配置
        """
        app_config = await self._load_app_config()
        app_config.auth_config = auth_config
        self.app_config_repository.save(app_config)
        return app_config.auth_config

    async def get_mcp_servers(self) -> List[ListMCPServerItem]:
        """获取MCP服务器列表(从DB读取)"""
        mcp_config = await self._load_mcp_config_from_db()

        mcp_servers = []
        mcp_client_manager = MCPClientManager(mcp_config=mcp_config)

        try:
            await mcp_client_manager.initialize()
            tools = mcp_client_manager.tools
            for server_name, server_config in mcp_config.mcpServers.items():
                mcp_servers.append(ListMCPServerItem(
                    server_name=server_name,
                    enabled=server_config.enabled,
                    transport=server_config.transport,
                    tools=[tool.name for tool in tools.get(server_name, [])]
                ))
        finally:
            await mcp_client_manager.cleanup()

        return mcp_servers

    async def _load_mcp_config_from_db(self) -> MCPConfig:
        """从DB加载全局MCP配置(用户自建配置含个人凭证,不进入设置页,DB不可用时抛异常)"""
        async with self._uow_factory() as uow:
            return await uow.mcp_server.get_global_as_config()

    async def _load_a2a_config_from_db(self) -> A2AConfig:
        """从DB加载全局A2A配置(用户自建配置含个人凭证,不进入设置页,DB不可用时抛异常)"""
        async with self._uow_factory() as uow:
            return await uow.a2a_server.get_global_as_config()

    async def _invalidate_a2a_cards(self) -> None:
        """失效A2A Agent Card缓存(失败仅告警,不阻断配置写入)"""
        try:
            await invalidate_agent_cards(self._prompt_cache)
        except Exception as e:
            logger.warning(f"A2A Agent Card cache invalidation error (does not affect config write): {e}")

    async def update_and_create_mcp_servers(self, mcp_config: MCPConfig) -> MCPConfig:
        """根据传递的数据新增或更新MCP配置(写入DB)

        Args:
            mcp_config: MCP 配置
        """
        async with self._uow_factory() as uow:
            for name, server_config in mcp_config.mcpServers.items():
                await uow.mcp_server.save(server_config, name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def delete_mcp_server(self, server_name: str) -> MCPConfig:
        """根据名字删除MCP服务(从DB删除)

        Args:
            server_name: 服务端名称
        """
        async with self._uow_factory() as uow:
            existing = await uow.mcp_server.get_by_name(server_name)
            if not existing:
                raise NotFoundError(localized("The MCP service [{server_name}] does not exist, please verify and try again", server_name=server_name))
            await uow.mcp_server.delete_by_name(server_name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def set_mcp_server_enabled(self, server_name: str, enabled: bool) -> MCPConfig:
        """更新MCP服务的启用状态(写入DB)

        Args:
            server_name: 服务端名称
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.mcp_server.get_by_name(server_name)
            if not config:
                raise NotFoundError(localized("The MCP service [{server_name}] does not exist, please verify and try again", server_name=server_name))
            config.enabled = enabled
            await uow.mcp_server.save(config, server_name)
        # 启停即改工具装配范围, 失效全量用户快照保证下个任务即时感知
        await invalidate_user_tool_config()
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def create_a2a_server(self, base_url: str) -> A2AConfig:
        """根据传递的配置新增a2a服务器(写入DB)

        Args:
            base_url: 基础 URL
        """
        a2a_server_config = A2AServerConfig(
            id=str(uuid.uuid4()),
            base_url=base_url,
            enabled=True,
        )
        async with self._uow_factory() as uow:
            await uow.a2a_server.save(a2a_server_config)
        await self._invalidate_a2a_cards()  # 新增服务立即可被会话发现
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()

    async def get_a2a_servers(self) -> List[ListA2AServerItem]:
        """获取A2A服务列表(从DB读取)"""
        a2a_config = await self._load_a2a_config_from_db()

        a2a_servers = []
        a2a_client_manager = A2AClientManager(a2a_config)

        try:
            # 1.初始化a2a客户端管理器
            await a2a_client_manager.initialize()

            # 2.获取Agent卡片列表
            agent_cards = a2a_client_manager.agent_cards

            # 3.组装响应结构
            for server_id, agent_card in agent_cards.items():
                a2a_servers.append(ListA2AServerItem(
                    id=server_id,
                    name=agent_card.get("name", ""),
                    description=agent_card.get("description", ""),
                    input_modes=agent_card.get("defaultInputModes", []),
                    output_modes=agent_card.get("defaultOutputModes", []),
                    streaming=agent_card.get("capabilities", {}).get("streaming", False),
                    push_notifications=agent_card.get("capabilities", {}).get("push_notifications", False),
                    enabled=agent_card.get("enabled", False),
                ))
        finally:
            # 4.清除客户端管理器资源
            await a2a_client_manager.cleanup()

        return a2a_servers

    async def set_a2a_server_enabled(self, a2a_id: str, enabled: bool) -> A2AConfig:
        """根据传递的id+enabled更新服务启用状态(写入DB)

        Args:
            a2a_id: A2A 服务端 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.a2a_server.get_by_id(a2a_id)
            if not config:
                raise NotFoundError(localized("The A2A service [{a2a_id}] does not exist, please verify and try again", a2a_id=a2a_id))
            config.enabled = enabled
            await uow.a2a_server.save(config)
        # 启停即改工具装配范围, 失效全量用户快照保证下个任务即时感知
        await self._invalidate_a2a_cards()
        await invalidate_user_tool_config()
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()

    async def delete_a2a_server(self, a2a_id: str) -> A2AConfig:
        """根据传递的id删除指定的a2a服务(从DB删除)

        Args:
            a2a_id: A2A 服务端 ID
        """
        async with self._uow_factory() as uow:
            existing = await uow.a2a_server.get_by_id(a2a_id)
            if not existing:
                raise NotFoundError(localized("The A2A service [{a2a_id}] does not exist, please verify and try again", a2a_id=a2a_id))
            await uow.a2a_server.delete_by_id(a2a_id)
        await self._invalidate_a2a_cards()  # 删除后立即从会话侧卡片列表移除
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()