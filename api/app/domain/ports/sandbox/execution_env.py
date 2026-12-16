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

"""执行环境能力声明 —— 「Web 云沙箱 + 桌面本地节点」双形态的执行面元数据层

定位(对标 Hermes BaseEnvironment 声明式属性 + Manus My Computer 执行面语义):
- Sandbox Protocol 的 env_type/capabilities 声明由此模块统一定型,
  工具层与提示词层据此感知"命令将在哪里执行、能做什么",而非硬编码沙箱假设
- 当前唯一后端为云端 Docker 沙箱(cloud_docker);桌面端本地节点(local_node)
  为规划中的第二执行面(v3 WSS 隧道就位后接入),类型词汇表先行定型以保证
  前向兼容——新增执行面时工具层无需修改提示词语义
"""
from dataclasses import dataclass

# 执行环境类型标识(Sandbox.env_type 取值)
ENV_TYPE_CLOUD_DOCKER = "cloud_docker"   # 云端 Docker 沙箱(现状,每会话独立容器)
ENV_TYPE_LOCAL_NODE = "local_node"       # 用户桌面本地节点(规划中,经 WSS 隧道受控执行)


@dataclass(frozen=True)
class SandboxCapabilities:
    """执行环境能力清单(声明式,不可变)

    用于执行面路由判定与提示词生成(E2 动态化);字段缺失语义为"不支持"。
    """
    label: str                                        # 人话名称(日志/提示词用)
    platform: str                                     # 平台标识,如 linux/amd64、windows
    is_local: bool = False                            # 是否运行在用户本机(本地节点安全敏感)
    has_internet: bool = False                        # 是否具备公网访问
    has_gui: bool = False                             # 是否具备 GUI/远程桌面(浏览器/VNC/Office)
    has_python: bool = False                          # 是否具备 Python 运行时
    extra_tools: tuple = ()                           # 标志性工具元组(人话,如 LibreOffice/Chromium)


# 云端 Docker 沙箱能力基线(与 docker_sandbox 镜像实际配置一致)
CLOUD_DOCKER_CAPABILITIES = SandboxCapabilities(
    label="云端 Linux 沙箱",
    platform="linux/amd64",
    is_local=False,
    has_internet=True,
    has_gui=True,
    has_python=True,
    extra_tools=("Chromium 浏览器(可 VNC 观看)", "LibreOffice 办公套件", "Node.js", "常见数据处理 Python 库"),
)
