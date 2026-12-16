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

"""生命周期域协作组件(7.0巨类拆分第一组件之三)

CancellationCoordinator: 跨副本停止感知与任务取消收尾
(SessionLifecycleGuard/SandboxBootstrap为7.0收官轮组件)
"""
from app.domain.sessions.lifecycle.cancellation_coordinator import CancellationCoordinator

__all__ = ["CancellationCoordinator"]
