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

"""Docker Swarm 多宿主调度后端

通过 docker.from_env().services.create() 创建单副本服务,
Swarm 自动将沙箱调度到集群中的可用节点,实现多宿主沙箱管理。

IP解析策略:
- 优先使用 overlay 网络 VIP + 服务名 DNS(在同 overlay 网络的 API 容器内可解析)
- 兜底: 通过 service.tasks() → container_id → containers.get() 取容器 IP

使用前提:
- docker swarm init --advertise-addr <MANAGER_IP>
- docker network create -d overlay --attachable <SANDBOX_SWARM_NETWORK>
- API容器必须加入该 overlay 网络(docker-stack.yml中配置)
- .env: SANDBOX_SCHEDULER_MODE=swarm, SANDBOX_SWARM_NETWORK=<overlay网络名>
"""
import asyncio
import logging
import uuid
from typing import Optional

import docker
from docker.errors import NotFound, APIError

from app.infrastructure.external.sandbox.runtime_config import (
    API_TOKEN_LABEL,
    SANDBOX_LABEL_PREFIX,
    build_runtime_security,
    split_csv,
)
from app.infrastructure.external.sandbox.scheduler import SandboxInfo, SandboxScheduler
from app.core.config import Settings
from app.core.system_settings import get_app_name

logger = logging.getLogger(__name__)


class SwarmScheduler(SandboxScheduler):
    """Docker Swarm 调度后端

    通过 services.create() 创建单副本服务,Swarm 自动调度到集群节点。
    每个沙箱 = 一个 replicated service (replicas=1),
    服务名 = 沙箱名(如 sandbox-a1b2c3d4),在 overlay 网络内可通过 DNS 解析。
    """

    # 沙箱服务标签(便于清理与审计:
    # docker service ls --filter label=${SANDBOX_LABEL_PREFIX}-managed=true)
    _SERVICE_LABELS = {
        f"{SANDBOX_LABEL_PREFIX}-role": "sandbox",
        f"{SANDBOX_LABEL_PREFIX}-managed": "true",
    }

    def __init__(self, settings: Settings) -> None:
        """构造 Swarm 调度器

        Args:
            settings: 系统配置(读取 sandbox_swarm_* 配置项)
        Raises:
            ValueError: SANDBOX_SWARM_NETWORK 未配置(Swarm模式必须指定overlay网络)
        """
        self._image = settings.sandbox_image
        self._name_prefix = settings.sandbox_name_prefix or "sandbox"
        self._overlay_network = settings.sandbox_swarm_network
        self._placement_constraints = settings.sandbox_swarm_placement_constraints or []
        self._task_ready_timeout = settings.sandbox_swarm_task_ready_timeout

        if not self._overlay_network:
            raise ValueError(
                "Swarm模式必须配置 SANDBOX_SWARM_NETWORK(overlay网络名)。"
                "请先执行: docker network create -d overlay --attachable <网络名>"
            )

        self._ttl_minutes = settings.sandbox_ttl_minutes
        self._chrome_args = settings.sandbox_chrome_args or ""
        self._https_proxy = settings.sandbox_https_proxy
        self._http_proxy = settings.sandbox_http_proxy
        self._no_proxy = settings.sandbox_no_proxy
        self._settings = settings

    def generate_name(self) -> str:
        """生成沙箱服务名: {prefix}-{8位hex uuid}"""
        return f"{self._name_prefix}-{str(uuid.uuid4())[:8]}"

    async def create(self, name: str, profile: str = "standard") -> SandboxInfo:
        """创建沙箱实例

        Args:
            name: 沙箱名称
            profile: 沙箱规格
        """
        # 1.生成运行时安全配置(令牌需随SandboxInfo返回,供DockerSandbox构造请求头)
        runtime_env, runtime_labels = build_runtime_security(self._settings)

        # 2.创建 Swarm 服务(同步SDK,包装为异步)
        await asyncio.to_thread(
            self._create_service_sync, name, runtime_env, runtime_labels, profile,
        )

        # 3.等待 task 进入 running 状态
        container_id = await self._wait_for_task_running(name)

        # 4.解析IP: 优先服务名DNS(overlay网络内自动解析),兜底容器IP
        ip = await self._resolve_service_ip(name, container_id)

        logger.info(f"Swarm sandbox service [{name}] created successfully, IP={ip}")
        return SandboxInfo(
            name=name,
            ip=ip,
            state="running",
            api_token=runtime_labels.get(API_TOKEN_LABEL),
        )

    def _create_service_sync(
        self, name: str, runtime_env: dict, runtime_labels: dict, profile: str = "standard",
    ) -> None:
        """同步创建 Swarm 服务"""
        docker_client = None
        try:
            docker_client = docker.from_env()

            # 构建环境变量
            env = {
                "APP_NAME": get_app_name(),
                "SERVICE_TIMEOUT_MINUTES": self._ttl_minutes,
                "CHROME_ARGS": self._chrome_args,
                "HTTPS_PROXY": self._https_proxy,
                "HTTP_PROXY": self._http_proxy,
                "NO_PROXY": self._no_proxy,
                **runtime_env,
            }

            # 构建资源限制(S2.4配置化,与Standalone等价: 默认2GB/2核;T3.2按档位分级)
            # 注: swarm Resources的CPU单位为nano CPUs(1核=1e9),由quota/period换算;
            # 容器API的nano_cpus参数在此类型中不存在(T3.1实测修正: 原nano_cpus
            # 字段名不合法,TypeError于services.create时抛出,mock测试未覆盖)
            if profile == "small":
                mem_limit = self._parse_mem_limit(self._settings.sandbox_profile_small_mem_limit)
                cpu_quota = self._settings.sandbox_profile_small_cpu_quota
            else:
                mem_limit = self._parse_mem_limit(self._settings.sandbox_mem_limit)
                cpu_quota = self._settings.sandbox_cpu_quota
            resources = docker.types.Resources(
                mem_limit=mem_limit,
                cpu_limit=cpu_quota * 1_000_000_000 // self._settings.sandbox_cpu_period,
            )

            # 放置约束(如 ["node.role==worker", "node.labels.sandbox==true"])
            # 注: 高层services.create接受constraints列表而非Placement对象(T3.1实测修正)
            constraints = self._placement_constraints or None

            # S2.4容器加固选项(默认空=不启用)
            # 注: swarm services API不支持容器级security_opt/cap_add/cap_drop
            # (仅容器API参数);配置了加固项时记录告警并跳过,不影响创建
            security_opt = split_csv(self._settings.sandbox_security_opt)
            cap_add = split_csv(self._settings.sandbox_cap_add)
            cap_drop = split_csv(self._settings.sandbox_cap_drop)
            if security_opt or cap_add or cap_drop:
                logger.warning(
                    f"Swarm service [{name}]: security_opt/cap_add/cap_drop not supported in swarm mode "
                    f"services API, skipped (configure task_template to enable)"
                )

            # 创建单副本服务
            docker_client.services.create(
                image=self._image,
                name=name,
                env=env,
                networks=[self._overlay_network],
                resources=resources,
                constraints=constraints,
                mode=docker.types.ServiceMode(mode="replicated", replicas=1),
                labels={**self._SERVICE_LABELS, **runtime_labels},
                # 日志限制(与Standalone一致)
                log_driver="json-file",
                log_driver_options={
                    "max-size": "50m",
                    "max-file": "2",
                },
            )
            logger.info(f"Swarm service [{name}] created, waiting for task scheduling...")

        except APIError as e:
            logger.error(f"Failed to create Swarm service [{name}] (Docker API error): {e}")
            raise Exception(f"创建Swarm服务失败: {e}")
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    @staticmethod
    def _parse_mem_limit(value: str) -> int:
        """将人类可读内存限制(如2g/512m)转换为字节数"""
        value = value.strip().lower()
        units = {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}
        if value[-1:] in units:
            return int(float(value[:-1]) * units[value[-1]])
        return int(value)

    async def _wait_for_task_running(self, service_name: str) -> Optional[str]:
        """轮询 service.tasks() 等待 task 进入 running 状态

        Returns:
            str: running task 的 container_id(用于IP解析兜底)
        Raises:
            Exception: 超时未就绪
        """
        deadline = asyncio.get_event_loop().time() + self._task_ready_timeout
        poll_interval = 1.0  # 1秒轮询

        while asyncio.get_event_loop().time() < deadline:
            tasks = await asyncio.to_thread(self._get_service_tasks_sync, service_name)
            for task in tasks:
                status = task.get("Status", {})
                state = status.get("State", "")
                if state == "running":
                    container_id = status.get("ContainerStatus", {}).get("ContainerID")
                    logger.info(f"Swarm service [{service_name}] task is running, container_id={container_id}")
                    return container_id
                elif state in ("failed", "rejected"):
                    err_msg = status.get("Err", "未知错误")
                    logger.error(f"Swarm service [{service_name}] task failed (state={state}): {err_msg}")
                    raise Exception(f"沙箱服务task调度失败(state={state}): {err_msg}")

            await asyncio.sleep(poll_interval)

        raise Exception(
            f"Swarm服务[{service_name}]task在{self._task_ready_timeout}秒内未进入running状态"
        )

    def _get_service_tasks_sync(self, service_name: str) -> list:
        """同步获取服务的task列表"""
        docker_client = None
        try:
            docker_client = docker.from_env()
            service = docker_client.services.get(service_name)
            return service.tasks()
        except NotFound:
            logger.error(f"Swarm service [{service_name}] not found")
            return []
        except Exception as e:
            logger.warning(f"Failed to get task list for Swarm service [{service_name}]: {e}")
            return []
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    async def _resolve_service_ip(
        self, service_name: str, container_id: Optional[str]
    ) -> Optional[str]:
        """解析沙箱服务IP

        优先策略: 服务名作为hostname(overlay网络内DNS自动解析为VIP)
        兜底策略: 通过container_id查询容器IP

        注意: 服务名DNS解析在API容器内(加入overlay网络)才会生效。
        此处返回服务名作为IP占位,实际解析由DockerSandbox._resolve_hostname_to_ip完成。
        """
        # 优先返回服务名(overlay网络内可通过DNS解析)
        # DockerSandbox._resolve_hostname_to_ip 会将其解析为实际VIP
        if service_name:
            return service_name

        # 兜底: 通过container_id查询容器IP
        if container_id:
            ip = await asyncio.to_thread(self._get_container_ip_by_id_sync, container_id)
            if ip:
                return ip

        logger.warning(f"Failed to resolve IP for Swarm service [{service_name}], falling back to service-name DNS")
        return service_name

    def _get_container_ip_by_id_sync(self, container_id: str) -> Optional[str]:
        """通过容器ID查询IP(兜底IP解析)"""
        docker_client = None
        try:
            docker_client = docker.from_env()
            container = docker_client.containers.get(container_id)
            container.reload()
            network_settings = container.attrs.get("NetworkSettings", {})
            ip = network_settings.get("IPAddress")
            if not ip:
                networks = network_settings.get("Networks", {})
                for net_config in networks.values():
                    if net_config.get("IPAddress"):
                        return net_config["IPAddress"]
            return ip
        except Exception as e:
            logger.warning(f"Failed to query IP by container ID [{container_id}]: {e}")
            return None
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
                service = docker_client.services.get(name)
                # 检查是否有 running task
                tasks = service.tasks()
                running = any(
                    t.get("Status", {}).get("State") == "running" for t in tasks
                )
                if not running:
                    logger.warning(f"Swarm service [{name}] exists but has no running task")
                    return None

                # IP: 优先服务名DNS
                return SandboxInfo(
                    name=name,
                    ip=name,  # overlay网络内DNS解析
                    state="running" if running else "exited",
                    # 回读创建时写入的API令牌标签(服务Spec级)
                    api_token=service.attrs.get("Spec", {}).get("Labels", {}).get(API_TOKEN_LABEL),
                )
            except NotFound:
                logger.warning(f"Swarm service [{name}] not found (may have been destroyed)")
                return None
            except APIError as e:
                logger.error(f"Docker API error while querying Swarm service [{name}]: {e}")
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
            service = docker_client.services.get(name)
            service.remove()
            logger.info(f"Swarm service [{name}] removed (tasks and containers cascade-deleted)")
            return True
        except NotFound:
            # 服务不存在视为成功(幂等)
            return True
        except Exception as e:
            logger.error(f"Failed to remove Swarm service [{name}]: {e}")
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

        container_id = await self._get_running_task_container_id(name)
        if not container_id:
            logger.warning(f"Swarm service [{name}] hibernate failed: no running task container found")
            return

        docker_client = None
        try:
            docker_client = docker.from_env()
            container = docker_client.containers.get(container_id)
            container.pause()
            logger.info(f"Swarm sandbox [{name}] hibernated (pause container: {container_id[:12]})")
        except Exception as e:
            logger.warning(f"Swarm sandbox [{name}] hibernate failed: {e}")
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

        container_id = await self._get_running_task_container_id(name)
        if not container_id:
            logger.warning(f"Swarm service [{name}] wake failed: no task container found")
            return False

        docker_client = None
        try:
            docker_client = docker.from_env()
            container = docker_client.containers.get(container_id)
            container.reload()
            if container.status == "paused":
                container.unpause()
                logger.info(f"Swarm sandbox [{name}] woken (unpause container: {container_id[:12]})")
            return True
        except NotFound:
            logger.warning(f"Swarm sandbox [{name}] wake failed: container not found (may have been reclaimed)")
            return False
        except Exception as e:
            logger.warning(f"Swarm sandbox [{name}] wake failed: {e}")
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
        docker_client = None
        try:
            docker_client = docker.from_env()
            docker_client.services.get(name)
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

    async def _get_running_task_container_id(self, service_name: str) -> Optional[str]:
        """获取服务running task的容器ID(用于pause/unpause操作)"""
        tasks = await asyncio.to_thread(self._get_service_tasks_sync, service_name)
        for task in tasks:
            status = task.get("Status", {})
            state = status.get("State", "")
            # paused状态也包含容器ID(用于wake时查找)
            if state in ("running", "paused"):
                return status.get("ContainerStatus", {}).get("ContainerID")
        return None
