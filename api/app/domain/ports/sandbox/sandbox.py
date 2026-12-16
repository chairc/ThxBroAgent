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

"""沙箱端口。

抽象会话沙箱的创建、文件操作、命令执行与销毁。
"""
from typing import Protocol, Optional, BinaryIO, Self

from app.domain.ports.integration.browser import Browser
from app.domain.ports.sandbox.execution_env import (
    CLOUD_DOCKER_CAPABILITIES,
    ENV_TYPE_CLOUD_DOCKER,
    SandboxCapabilities,
)
from app.domain.ports.llm.llm import LLM
from app.domain.agents.models.tool_result import ToolResult


class Sandbox(Protocol):
    """沙箱服务扩展协议，包含文件工具协议、Shell工具协议以及沙箱本身的扩展

    执行面元数据(env_type/capabilities)支撑「云端沙箱+本地节点」双形态路由:
    实现方声明自身类型与能力清单,工具层/提示词层据此适配,不硬编码沙箱假设;
    Protocol 属性运行期不强制(鸭子类型),消费方以 getattr 防御式读取。
    """

    async def exec_command(self, session_id: str, exec_dir: str, command: str, timeout: Optional[int] = None) -> ToolResult:
        """在沙箱中执行命令

        Args:
            session_id: 会话 ID
            exec_dir: 执行目录
            command: 要执行的命令
            timeout: 超时秒数；None 使用默认值

        Returns:
            ToolResult: 命令输出与状态
        """
        ...

    async def read_shell_output(
            self,
            session_id: str,
            console: bool = False,
            offset: Optional[int] = None,
    ) -> ToolResult:
        """读取 Shell 输出

        Args:
            session_id: 会话 ID
            console: True 返回控制台记录，False 返回标准输出
            offset: 增量游标；None 从头读取

        Returns:
            ToolResult: Shell 输出
        """
        ...

    async def wait_process(self, session_id: str, seconds: Optional[int] = None) -> ToolResult:
        """等待进程执行

        Args:
            session_id: 会话 ID
            seconds: 等待秒数；None 使用默认值

        Returns:
            ToolResult: 等待结果
        """
        ...

    async def write_shell_input(
            self,
            session_id: str,
            input_text: str,
            press_enter: bool = True,
    ) -> ToolResult:
        """向运行中的进程写入输入

        Args:
            session_id: 会话 ID
            input_text: 输入文本
            press_enter: 是否追加回车

        Returns:
            ToolResult: 写入结果
        """
        ...

    async def kill_process(self, session_id: str) -> ToolResult:
        """终止沙箱中的进程

        Args:
            session_id: 会话 ID

        Returns:
            ToolResult: 终止结果
        """
        ...

    async def write_file(
            self,
            filepath: str,
            content: str,
            append: bool = False,
            leading_newline: bool = False,
            trailing_newline: bool = False,
            sudo: bool = False,
    ) -> ToolResult:
        """写入沙箱文件

        Args:
            filepath: 文件路径
            content: 写入内容
            append: 是否追加模式
            leading_newline: 写入前是否加空行
            trailing_newline: 写入后是否加空行
            sudo: 是否以超级权限写入

        Returns:
            ToolResult: 写入结果
        """
        ...

    async def read_file(
            self,
            filepath: str,
            start_line: Optional[int] = None,
            end_line: Optional[int] = None,
            sudo: bool = False,
            max_length: int = 10000
    ) -> ToolResult:
        """读取沙箱文件内容

        Args:
            filepath: 文件路径
            start_line: 起始行号
            end_line: 结束行号
            sudo: 是否以超级权限读取
            max_length: 最大返回字符数

        Returns:
            ToolResult: 文件内容
        """
        ...

    async def check_file_exists(self, filepath: str) -> ToolResult:
        """判断文件是否存在

        Args:
            filepath: 文件路径

        Returns:
            ToolResult: 存在性结果
        """
        ...

    async def delete_file(self, filepath: str) -> ToolResult:
        """删除沙箱文件

        Args:
            filepath: 文件路径

        Returns:
            ToolResult: 删除结果
        """
        ...

    async def list_files(self, dir_path: str) -> ToolResult:
        """列出目录下的文件

        Args:
            dir_path: 目录路径

        Returns:
            ToolResult: 文件列表
        """
        ...

    async def replace_in_file(
            self,
            filepath: str,
            old_str: str,
            new_str: str,
            sudo: bool = False,
    ) -> ToolResult:
        """替换文件内容

        Args:
            filepath: 文件路径
            old_str: 原文本
            new_str: 新文本
            sudo: 是否以超级权限写入

        Returns:
            ToolResult: 替换结果
        """
        ...

    async def search_in_file(self, filepath: str, regex: str, sudo: bool = False) -> ToolResult:
        """按正则检索文件内容

        Args:
            filepath: 文件路径
            regex: 正则表达式
            sudo: 是否以超级权限读取

        Returns:
            ToolResult: 检索结果
        """
        ...

    async def find_files(self, dir_path: str, glob_pattern: str) -> ToolResult:
        """按 glob 模式查找文件

        Args:
            dir_path: 目录路径
            glob_pattern: glob 模式

        Returns:
            ToolResult: 匹配文件列表
        """
        ...

    async def upload_file(
            self,
            file_data: BinaryIO,
            filepath: str,
            filename: str = None,
    ) -> ToolResult:
        """上传文件到沙箱

        Args:
            file_data: 文件二进制流
            filepath: 目标路径
            filename: 文件名

        Returns:
            ToolResult: 上传结果
        """
        ...

    async def download_file(self, filepath: str) -> BinaryIO:
        """从沙箱下载文件

        Args:
            filepath: 文件路径

        Returns:
            BinaryIO: 文件二进制流
        """
        ...

    async def get_file_size(self, filepath: str) -> int:
        """获取沙箱文件大小

        Args:
            filepath: 文件路径

        Returns:
            int: 文件字节数；失败返回 -1
        """
        ...

    async def ensure_sandbox(self) -> None:
        """确保当前沙箱存在，如果不存在会创建"""
        ...

    async def destroy(self) -> bool:
        """销毁当前沙箱实例"""
        ...

    async def hibernate(self) -> None:
        """冻结沙箱(Cgroups freezer),释放CPU但保留内存

        并发优化: 替代destroy()用于空闲场景
        - pause: 0.1s,保留内存状态,唤醒后直接复用
        - destroy: 2~5s重建+10s初始化+LLM上下文重建
        """
        ...

    async def wake(self) -> bool:
        """唤醒休眠的沙箱,恢复执行

        并发优化: 配合hibernate()使用,unpause恢复容器运行
        Returns: True=唤醒成功, False=唤醒失败(容器可能已被回收)
        """
        ...

    async def get_browser(
            self,
            llm: Optional[LLM] = None,
            multimodal_llm: Optional[LLM] = None,
    ) -> Browser:
        """获取沙箱中的浏览器实例

        Args:
            llm: 文本LLM(可选),用于浏览器长页面内容摘要
            multimodal_llm: 多模态LLM(可选),用于visual_click视觉点击兜底;None时降级不可用
        """
        ...

    @property
    def id(self) -> str:
        """只读属性，返回沙箱的id"""
        ...

    @property
    def env_type(self) -> str:
        """只读属性,执行环境类型标识(execution_env.ENV_TYPE_*,如 cloud_docker/local_node)"""
        return ENV_TYPE_CLOUD_DOCKER

    @property
    def capabilities(self) -> SandboxCapabilities:
        """只读属性,执行环境能力清单(提示词生成/执行面路由判定依据)"""
        return CLOUD_DOCKER_CAPABILITIES

    @property
    def cdp_url(self) -> str:
        """只读属性，返回沙箱的cdp链接(操控浏览器的)"""
        ...

    @property
    def vnc_url(self) -> str:
        """只读属性，获取沙箱的vnc链接(远程桌面链接)"""
        ...

    @classmethod
    async def create(cls) -> Self:
        """类方法，用于快速创建一个沙箱"""
        ...

    @classmethod
    async def get(cls, id: str) -> Optional[Self]:
        """按 ID 获取沙箱实例

        Args:
            id: 沙箱 ID

        Returns:
            Sandbox | None: 沙箱实例；不存在返回 None
        """
        ...
