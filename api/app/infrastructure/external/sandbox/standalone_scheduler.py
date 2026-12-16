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

"""单机 Docker 调度后端(Standalone模式)

包装原 DockerSandbox 的 docker.from_env().containers.* 调用逻辑,
行为零变更: 完全复用原 _create_task / destroy / get / hibernate / wake 逻辑,
仅将其从 DockerSandbox 类方法迁移到本类实例方法,返回 SandboxInfo。

默认调度后端(SANDBOX_SCHEDULER_MODE=standalone),无需 Docker Swarm。
"""
import asyncio
import logging
import uuid
from typing import Optional

import docker
from docker.errors import NotFound, APIError
from docker.models.resource import Model

from app.infrastructure.external.sandbox.runtime_config import (
    API_TOKEN_LABEL,
    build_runtime_security,
    split_csv,
)
from app.infrastructure.external.sandbox.scheduler import SandboxInfo, SandboxScheduler
from app.core.config import Settings
from app.core.system_settings import get_app_name

logger = logging.getLogger(__name__)


class StandaloneScheduler(SandboxScheduler):
    """单机 Docker 调度后端

    通过 docker.from_env().containers.run() 创建容器,
    通过 containers.get() 查询, containers.remove() 销毁。
    所有 Docker SDK 同步调用通过 asyncio.to_thread 包装为异步。
    """

    def __init__(self, settings: Settings) -> None:
        """构造调度器,缓存配置项避免频繁读取"""
        self._image = settings.sandbox_image
        self._name_prefix = settings.sandbox_name_prefix or "sandbox"
        self._network = settings.sandbox_network
        self._ttl_minutes = settings.sandbox_ttl_minutes
        self._chrome_args = settings.sandbox_chrome_args or ""
        self._https_proxy = settings.sandbox_https_proxy
        self._http_proxy = settings.sandbox_http_proxy
        self._no_proxy = settings.sandbox_no_proxy
        # S2安全与配额配置
        self._settings = settings

    def generate_name(self) -> str:
        """生成沙箱容器名: {prefix}-{8位hex uuid}"""
        return f"{self._name_prefix}-{str(uuid.uuid4())[:8]}"

    async def create(self, name: str, profile: str = "standard") -> SandboxInfo:
        """创建沙箱实例

        Args:
            name: 沙箱名称
            profile: 沙箱规格
        """
        return await asyncio.to_thread(self._create_container_sync, name, profile)

    def _resolve_resource_limits(self, profile: str) -> dict:
        """按规格档位解析容器资源限制(T3.2)

        standard=配置基线(零行为变化);small=轻任务密度档。
        未知档位回退standard并记录(防御性,配置错误不阻断创建)。
        """
        if profile == "small":
            return {
                "mem_limit": self._settings.sandbox_profile_small_mem_limit,
                "memswap_limit": self._settings.sandbox_profile_small_memswap_limit,
                "cpu_quota": self._settings.sandbox_profile_small_cpu_quota,
                "cpu_period": self._settings.sandbox_cpu_period,
                "pids_limit": self._settings.sandbox_profile_small_pids_limit,
            }
        if profile != "standard":
            logger.warning(f"Unknown sandbox profile [{profile}], falling back to standard")
        return {
            "mem_limit": self._settings.sandbox_mem_limit,
            "memswap_limit": self._settings.sandbox_memswap_limit,
            "cpu_quota": self._settings.sandbox_cpu_quota,
            "cpu_period": self._settings.sandbox_cpu_period,
            "pids_limit": self._settings.sandbox_pids_limit,
        }

    def _create_container_sync(self, name: str, profile: str = "standard") -> SandboxInfo:
        """同步创建容器(原 _create_task 逻辑,行为零变更)"""
        docker_client = None
        try:
            docker_client = docker.from_env()

            # S2安全纵深: 注入API令牌/VNC密码等运行时安全配置
            runtime_env, runtime_labels = build_runtime_security(self._settings)

            # 预配置容器信息(与原 _create_task 完全一致)
            limits = self._resolve_resource_limits(profile)
            container_config = {
                "image": self._image,
                "name": name,
                "detach": True,
                "remove": True,
                "environment": {
                    "APP_NAME": get_app_name(),
                    "SERVICE_TIMEOUT_MINUTES": self._ttl_minutes,
                    "CHROME_ARGS": self._chrome_args,
                    "HTTPS_PROXY": self._https_proxy,
                    "HTTP_PROXY": self._http_proxy,
                    "NO_PROXY": self._no_proxy,
                    **runtime_env,
                },
                "labels": runtime_labels,
                # 并发优化: 容器资源限制,防止单沙箱拖垮宿主(S2.4配置化+T3.2分级)
                **limits,
                "log_config": {
                    "type": "json-file",
                    "config": {"max-size": "50m", "max-file": "2"}
                }
            }

            # S2.4容器加固选项: 按需启用(默认空=维持现状,零回归)
            security_opt = split_csv(self._settings.sandbox_security_opt)
            if security_opt:
                container_config["security_opt"] = security_opt
            cap_add = split_csv(self._settings.sandbox_cap_add)
            if cap_add:
                container_config["cap_add"] = cap_add
            cap_drop = split_csv(self._settings.sandbox_cap_drop)
            if cap_drop:
                container_config["cap_drop"] = cap_drop

            if self._network:
                container_config["network"] = self._network

            container = docker_client.containers.run(**container_config)
            container.reload()
            ip = self._get_container_ip(container)

            return SandboxInfo(
                name=name,
                ip=ip,
                state="running",
                created_at=container.attrs.get("Created"),
                api_token=runtime_labels.get(API_TOKEN_LABEL),
            )
        except Exception as e:
            logger.error(f"Failed to create Docker sandbox container [{name}]: {e}")
            raise Exception(f"创建Docker沙箱容器失败: {e}")

        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def get(self, name: str) -> Optional[SandboxInfo]:
        """获取沙箱实例

        Args:
            name: 沙箱名称
        """
        docker_client = None
        try:
            docker_client = docker.from_env()
            try:
                container = docker_client.containers.get(name)
                container.reload()

                if container.status != "running":
                    logger.warning(f"Container exists but is not running, container name: {name}")
                    return None

                ip = self._get_container_ip(container)
                if not ip:
                    return None

                return SandboxInfo(
                    name=name,
                    ip=ip,
                    state=container.status,
                    created_at=container.attrs.get("Created"),
                    # 回读创建时写入的API令牌标签,供DockerSandbox构造认证请求头
                    api_token=container.attrs.get("Config", {}).get("Labels", {}).get(API_TOKEN_LABEL),
                )
            except NotFound:
                logger.warning(f"Container not found, may have been destroyed: {name}")
                return None
            except APIError as e:
                logger.error(f"Docker API error: {e}")
                return None
        except Exception as e:
            logger.error(f"Unknown error while getting sandbox: {e}")
            return None
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def destroy(self, name: str) -> bool:
        """销毁沙箱实例

        Args:
            name: 沙箱名称
        """
        if not name:
            return True

        docker_client = None
        try:
            docker_client = docker.from_env()
            docker_client.containers.get(name).remove(force=True)
            return True
        except NotFound:
            # 容器不存在视为成功(幂等)
            return True
        except Exception as e:
            logger.error(f"Failed to remove Docker container [{name}]: {e}")
            return False
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def hibernate(self, name: str) -> None:
        """休眠沙箱实例

        Args:
            name: 沙箱名称
        """
        if not name:
            return

        docker_client = None
        try:
            docker_client = docker.from_env()
            container = docker_client.containers.get(name)
            container.pause()
            logger.info(f"Sandbox [{name}] hibernated (pause)")
        except Exception as e:
            logger.warning(f"Sandbox [{name}] hibernate failed: {e}")
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def wake(self, name: str) -> bool:
        """唤醒休眠的沙箱实例

        Args:
            name: 沙箱名称
        """
        if not name:
            return False

        docker_client = None
        try:
            docker_client = docker.from_env()
            container = docker_client.containers.get(name)
            container.reload()
            if container.status == "paused":
                container.unpause()
                logger.info(f"Sandbox [{name}] woken (unpause)")
            return True
        except NotFound:
            logger.warning(f"Sandbox [{name}] wake failed: container not found (may have been reclaimed)")
            return False
        except Exception as e:
            logger.warning(f"Sandbox [{name}] wake failed: {e}")
            return False
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def exists(self, name: str) -> bool:
        """判断沙箱实例是否存在

        Args:
            name: 沙箱名称

        Returns:
            bool: 存在返回 True
        """
        if not name:
            return False
        try:
            return await asyncio.to_thread(self._check_exists_sync, name)
        except Exception:
            return False

    def _check_exists_sync(self, name: str) -> bool:
        """同步检查容器是否存在"""
        docker_client = None
        try:
            docker_client = docker.from_env()
            docker_client.containers.get(name)
            return True
        except NotFound:
            return False
        except Exception:
            return False
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    @staticmethod
    def _get_container_ip(container: Model) -> str:
        """根据容器获取IP(原 DockerSandbox._get_container_ip 逻辑)"""
        network_settings = container.attrs["NetworkSettings"]
        # 新版Docker Engine对仅挂自定义网络(非默认bridge)的容器,NetworkSettings
        # 不再提供顶层IPAddress字段(实锤: sandbox inspect仅有Networks.*.IPAddress),
        # 直接用[]取值抛KeyError:'IPAddress'。改用.get()空值后走下方Networks兜底。
        ip_address = network_settings.get("IPAddress")

        if not ip_address and "Networks" in network_settings:
            networks = network_settings["Networks"]
            for network_config in networks.values():
                if "IPAddress" in network_config and network_config["IPAddress"]:
                    ip_address = network_config["IPAddress"]
                    break

        return ip_address
