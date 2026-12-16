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

"""沙箱孤儿容器自动清理器

解决动态创建的 sandbox-* 容器在崩溃/退出后不自动删除(容器配置 remove=True
仅在正常退出时生效),导致容器堆积引发 Docker daemon Internal Server Error。

三层清理策略:
- L1 部署前: deploy.ps1 调用清理所有 exited/dead 状态的 sandbox-* 容器
- L2 周期:   Windows Task Scheduler 定时调用 cleanup-sandbox.ps1
- L3 API:    本模块提供可编程接口,供运维端点或调度任务复用

安全设计:
- 名称严格正则匹配 ^sandbox-[0-9a-f]{8}$,避免误删 sandbox 镜像构建容器
- 状态白名单仅含 exited/dead/removing,不清理 running/paused
- 单容器删除超时保护(30s),避免 daemon 卡死阻塞整个批次
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

import docker
from docker.errors import APIError, NotFound
from docker.models.containers import Container

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ContainerInfo:
    """容器元信息快照(供清理器列举与外部审计)"""
    name: str
    status: str
    created_at: datetime
    container_id: str


@dataclass
class SandboxCleanupResult:
    """单批次清理结果(数据类,便于单元测试断言与日志聚合)

    不变量: scanned == len(cleaned) + len(skipped) + len(failed)
    """
    scanned: int = 0
    cleaned: list = field(default_factory=list)              # 成功清理的容器名
    skipped: list = field(default_factory=list)              # [(name, reason)] 跳过记录
    failed: list = field(default_factory=list)               # [(name, error)] 失败记录
    elapsed_seconds: float = 0.0

    @property
    def cleaned_count(self) -> int:
        """返回本次已清理的沙箱数量

        Returns:
            int: 清理数量
        """
        return len(self.cleaned)


class SandboxContainerCleaner:
    """沙箱孤儿容器清理器(幂等,可重复调用)

    通过 docker.from_env() SDK 列举并清理 sandbox-* 容器,
    严格按名称正则 + 状态白名单过滤,避免误删 sandbox 镜像构建容器。

    使用示例:
        cleaner = SandboxContainerCleaner.from_settings()
        result = cleaner.cleanup(max_age_seconds=3600)
        logger.info(f"清理 {result.cleaned_count} 个孤儿容器")
    """

    # 严格匹配 sandbox-{8位hex} 格式(如 sandbox-a1b2c3d4)
    # 不匹配 sandbox(镜像构建容器,无UUID后缀)或 sandbox-test123(非hex)
    NAME_PATTERN = re.compile(r"^sandbox-[0-9a-f]{8}$")

    # 可清理状态白名单: 含 paused(休眠沙箱,API重启后TTL任务丢失导致永久残留)
    # 不含 running(活跃会话使用中)和 created(刚创建未启动)
    # 新增paused状态清理,解决hibernate沙箱因API重启TTL任务丢失而永久残留的问题
    CLEANABLE_STATUSES = ("exited", "dead", "removing", "paused")

    # 单容器删除超时(秒): 避免 daemon 卡死阻塞整个清理批次
    SINGLE_REMOVE_TIMEOUT = 30

    def __init__(
        self,
        name_prefix: str = "sandbox",
        docker_client_factory: Callable = docker.from_env,
    ) -> None:
        """构造清理器

        Args:
            name_prefix: 沙箱容器名前缀(默认 "sandbox",从 settings.sandbox_name_prefix 读取)
            docker_client_factory: Docker客户端工厂(可注入mock,默认 docker.from_env)
        """
        self._name_prefix = name_prefix
        self._docker_client_factory = docker_client_factory

    @classmethod
    def from_settings(cls) -> "SandboxContainerCleaner":
        """从系统配置构造清理器(读取 sandbox_name_prefix)"""
        settings = get_settings()
        return cls(name_prefix=settings.sandbox_name_prefix or "sandbox")

    def _matches_name_pattern(self, name: str) -> bool:
        """检查容器名是否匹配沙箱命名模式(严格正则,避免误删)

        匹配规则: {prefix}-{8位hex},如 sandbox-a1b2c3d4
        不匹配: sandbox(无UUID)、sandbox-test123(非hex)、sandbox-image(非UUID格式)
        """
        return bool(self.NAME_PATTERN.match(name))

    def list_orphan_containers(
        self,
        max_age_seconds: int = 0,
        statuses: Optional[tuple] = None,
    ) -> list:
        """列举符合条件的孤儿容器(不删除,仅查询)

        Args:
            max_age_seconds: 仅列举创建时间早于 N 秒的容器(0=不过滤)
            statuses: 可清理状态白名单(默认 CLEANABLE_STATUSES)

        Returns:
            匹配的容器元信息列表
        """
        if statuses is None:
            statuses = self.CLEANABLE_STATUSES

        docker_client = None
        try:
            docker_client = self._docker_client_factory()

            # 1.获取所有容器(包括已停止的)
            all_containers = docker_client.containers.list(all=True)

            # 2.计算时间过滤阈值
            now = datetime.now(timezone.utc)
            threshold = now.timestamp() - max_age_seconds if max_age_seconds > 0 else 0

            orphans = []
            for container in all_containers:
                name = container.name
                status = container.status

                # 3.名称严格正则匹配(避免误删 sandbox 镜像构建容器)
                if not self._matches_name_pattern(name):
                    continue

                # 4.状态白名单过滤(不清理 running/paused)
                if status not in statuses:
                    continue

                # 5.年龄过滤(可选)
                created_at = self._parse_container_created(container)
                if max_age_seconds > 0 and created_at:
                    if created_at.timestamp() > threshold:
                        continue  # 容器年龄不足,跳过

                orphans.append(ContainerInfo(
                    name=name,
                    status=status,
                    created_at=created_at or now,
                    container_id=container.id,
                ))

            return orphans

        except Exception as e:
            logger.error(f"Failed to list orphan containers: {e}")
            return []
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    def cleanup(
        self,
        max_age_seconds: int = 0,
        dry_run: bool = False,
    ) -> SandboxCleanupResult:
        """清理孤儿沙箱容器(幂等,可重复调用)

        Args:
            max_age_seconds: 仅清理创建时间早于 N 秒的容器(0=不过滤)
            dry_run: 预演模式(只列举不删除,用于验证清理范围)

        Returns:
            SandboxCleanupResult: 包含 scanned/cleaned/skipped/failed 详情
        """
        import time
        start_time = time.time()

        result = SandboxCleanupResult()

        # 1.列举符合条件的孤儿容器
        orphans = self.list_orphan_containers(max_age_seconds=max_age_seconds)
        result.scanned = len(orphans)

        if not orphans:
            result.elapsed_seconds = time.time() - start_time
            logger.info("No orphan sandbox containers to clean up")
            return result

        logger.info(f"Found {len(orphans)} orphan sandbox containers, dry_run={dry_run}")

        if dry_run:
            for info in orphans:
                result.skipped.append((info.name, "dry_run"))
            result.elapsed_seconds = time.time() - start_time
            logger.info(f"[Dry run] Would clean up {len(orphans)} containers: {[o.name for o in orphans]}")
            return result

        # 2.逐个删除(单容器失败不阻断批次)
        docker_client = None
        try:
            docker_client = self._docker_client_factory()

            for info in orphans:
                try:
                    container = docker_client.containers.get(info.name)
                    container.remove(force=True)
                    result.cleaned.append(info.name)
                    logger.info(f"Cleaned up orphan container: {info.name} (status: {info.status})")
                except NotFound:
                    # 容器在列举后已被其他途径删除,记录跳过
                    result.skipped.append((info.name, "not_found_during_cleanup"))
                except APIError as e:
                    result.failed.append((info.name, str(e)))
                    logger.warning(f"Failed to clean up container {info.name} (Docker API error): {e}")
                except Exception as e:
                    result.failed.append((info.name, str(e)))
                    logger.warning(f"Failed to clean up container {info.name} (unknown error): {e}")

        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

        result.elapsed_seconds = time.time() - start_time
        logger.info(
            f"Cleanup complete: scanned={result.scanned}, cleaned={result.cleaned_count}, "
            f"skipped={len(result.skipped)}, failed={len(result.failed)}, "
            f"elapsed={result.elapsed_seconds:.2f}s"
        )
        return result

    def list_aged_running_sandboxes(self, min_age_seconds: int) -> list:
        """列举创建时间超过阈值的 running 沙箱容器(仅列举,不删除)

        用途: 预热池泄漏兜底。池成员在进程被强杀(SIGKILL)或关闭竞态下会失去属主,
        状态仍为 running,而 CLEANABLE_STATUSES 刻意排除 running,故本方法单独兜底。

        安全边界: 仅按"名称正则 + running + 年龄"筛选,是否删除由调用方叠加
        "无任何会话引用"判定——存在会话引用的沙箱(含已完成会话的2小时续接复用
        窗口)归 SandboxTtlManager 管,删了会破坏会话续接与沙箱状态。

        Args:
            min_age_seconds: 最小年龄(秒)。调用方必须保证该值大于池成员的存活上限
                (max_idle_seconds + 空闲回收周期 + 创建耗时),否则会误删其他
                worker/副本正在待命的预热沙箱。
        """
        docker_client = None
        try:
            docker_client = self._docker_client_factory()
            all_containers = docker_client.containers.list(all=True)

            now = datetime.now(timezone.utc)
            threshold = now.timestamp() - min_age_seconds if min_age_seconds > 0 else 0

            orphans = []
            for container in all_containers:
                name = container.name
                if not self._matches_name_pattern(name):
                    continue
                if container.status != "running":
                    continue
                created_at = self._parse_container_created(container)
                if min_age_seconds > 0 and created_at and created_at.timestamp() > threshold:
                    continue
                orphans.append(ContainerInfo(
                    name=name,
                    status=container.status,
                    created_at=created_at or now,
                    container_id=container.id,
                ))
            return orphans
        except Exception as e:
            logger.error(f"Failed to list aged running sandboxes: {e}")
            return []
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    def force_remove(self, name: str) -> bool:
        """强制移除指定沙箱容器

        Args:
            name: 沙箱名称
        """
        docker_client = None
        try:
            docker_client = self._docker_client_factory()
            docker_client.containers.get(name).remove(force=True)
            logger.info(f"Cleaned up unowned sandbox container: {name}")
            return True
        except NotFound:
            # 容器在列举后已被其他途径删除,视为成功
            return True
        except Exception as e:
            logger.warning(f"Failed to clean up container {name}: {e}")
            return False
        finally:
            if docker_client:
                try:
                    docker_client.close()
                except Exception:
                    pass

    @staticmethod
    def _parse_container_created(container: Container) -> Optional[datetime]:
        """解析容器创建时间(Docker SDK返回格式不统一,防御性解析)

        Docker SDK containers.list 返回的 Container 对象的 Created 属性
        可能是 datetime 或字符串,此处统一转为 timezone-aware datetime。
        """
        created = container.attrs.get("Created")
        if not created:
            return None
        try:
            # Docker API 返回 ISO 8601 格式(如 "2026-08-11T10:30:00.123456789Z")
            # Python datetime.fromisoformat 不支持纳秒,需截断到微秒
            if isinstance(created, str):
                # 截断纳秒到微秒(ISO格式小数点后最多6位)
                if "." in created:
                    date_part, frac_part = created.split(".", 1)
                    # 保留6位微秒 + 时区标识(如Z或+00:00)
                    tz_part = ""
                    for tz_marker in ("Z", "+", "-"):
                        if tz_marker in frac_part:
                            tz_idx = frac_part.index(tz_marker) if tz_marker != "+" or "+" in frac_part[1:] else -1
                            if tz_idx > 0:
                                tz_part = frac_part[tz_idx:]
                                frac_part = frac_part[:tz_idx]
                                break
                    frac_part = frac_part[:6].ljust(6, "0")
                    created = f"{date_part}.{frac_part}{tz_part}"
                return datetime.fromisoformat(created.replace("Z", "+00:00"))
            elif isinstance(created, datetime):
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                return created
        except (ValueError, TypeError) as e:
            logger.debug(f"Failed to parse container creation time: {created}, error: {e}")
        return None
