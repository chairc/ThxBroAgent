#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生命周期域协作组件(7.0巨类拆分第一组件之三)

CancellationCoordinator: 跨副本停止感知与任务取消收尾
(SessionLifecycleGuard/SandboxBootstrap为7.0收官轮组件)
"""
from app.domain.sessions.lifecycle.cancellation_coordinator import CancellationCoordinator

__all__ = ["CancellationCoordinator"]
