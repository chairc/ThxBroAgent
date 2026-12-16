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

"""
@Time    : 2025/05/12 14:36

@File    : file.py
"""
import asyncio
import glob
import logging
import os.path
import re
import tempfile
import uuid
from typing import List, Optional

from fastapi import UploadFile

from app.interfaces.errors.exceptions import (
    NotFoundException,
    BadRequestException,
    AppException
)
from app.models.file import (
    FileReadResult,
    FileWriteResult,
    FileReplaceResult,
    FileSearchResult,
    FileFindResult,
    FileUploadResult,
    FileCheckResult,
    FileDeleteResult
)
from app.core import metrics

logger = logging.getLogger(__name__)


# === find_files 防护常量 ===
# 系统目录黑名单：禁止从这些目录发起递归扫描，避免 glob 进入 /proc /sys 等虚拟文件系统挂起
_FORBIDDEN_SCAN_ROOTS = frozenset({
    "/", "/proc", "/sys", "/dev", "/boot", "/run", "/snap",
    "/lib", "/lib32", "/lib64", "/libx32", "/sbin", "/bin",
})

# 递归搜索超时(秒)：** 模式扫描全树，15s 上限避免挂起
_RECURSIVE_GLOB_TIMEOUT = 15
# 非递归搜索超时(秒)：单目录列举，30s 上限
_NORMAL_GLOB_TIMEOUT = 30

# 用户正则长度上限(字符)：防御超长正则构造的ReDoS面
_MAX_REGEX_LENGTH = 512


def _is_forbidden_scan_root(dir_path: str) -> bool:
    """判断目录是否在系统目录黑名单中

    同时检查原始路径和 realpath 解析后的路径，
    兼容路径尾部斜杠、软链接(如 /lib -> /usr/lib)。
    """
    # 先检查原始路径(覆盖用户显式指定的系统目录)
    if dir_path in _FORBIDDEN_SCAN_ROOTS:
        return True
    # 再检查 realpath 解析后的路径(覆盖软链接指向系统目录的情况)
    try:
        real = os.path.realpath(dir_path)
    except (OSError, ValueError):
        # 路径无法解析时，按字面值比较兜底
        real = dir_path
    return real in _FORBIDDEN_SCAN_ROOTS


class FileService:
    """文件沙箱服务"""

    def __init__(self) -> None:
        pass

    @classmethod
    async def read_file(
            cls,
            filepath: str,
            start_line: Optional[int] = None,
            end_line: Optional[int] = None,
            sudo: bool = False,
            max_length: Optional[int] = 10000,
    ) -> FileReadResult:
        """根据传递的文件路径+起始行号+权限+最大长度读取文件内容"""
        try:
            # 1.检测在当前权限下能否获取该文件
            if not os.path.exists(filepath) and not sudo:
                logger.error(f"File to read does not exist or permission denied: {filepath}")
                raise NotFoundException(f"要读取的文件不存在或无权限: {filepath}")

            # 2.ubuntu系统下统一使用utf-8编码
            encoding = "utf-8"

            # 3.判断是否为sudo，如果是sudo系统则以参数数组方式调用命令读取文件
            #    (exec数组传参杜绝shell拼接注入，`--`防止路径以`-`开头被解析为选项)
            if sudo:
                process = await asyncio.create_subprocess_exec(
                    "sudo", "cat", "--", filepath,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )

                # 4.读取子进程的输出，并等待子进程结束
                stdout, stderr = await process.communicate()

                # 5.判断子进程的状态是否正常结束
                if process.returncode != 0:
                    raise BadRequestException(f"阅读文件失败: {stderr.decode(errors='replace')}")

                # 6.读取输出内容
                content = stdout.decode(encoding, errors="replace")
            else:
                # 8.创建一个内部读取函数
                def async_read_file() -> str:
                    try:
                        with open(filepath, "r", encoding=encoding) as f:
                            return f.read()
                    except Exception as async_read_file_exception:
                        raise AppException(msg=f"读取文件失败: {str(async_read_file_exception)}")

                # 9.使用asyncio创建线程读取文件
                content = await asyncio.to_thread(async_read_file)

            # 10.判断是否传递了读取范围
            if start_line is not None or end_line is not None:
                # 11.将内容切割成行，并且提取指定范围行号的数据
                lines = content.splitlines()
                start = start_line if start_line is not None else 0
                end = end_line if end_line is not None else len(lines)
                content = "\n".join(lines[start:end])

            # 12.裁切下数据长度
            if max_length is not None and 0 < max_length < len(content):
                content = content[:max_length] + "(truncated)"

            return FileReadResult(filepath=filepath, content=content)
        except Exception as e:
            # 13.判断异常类型执行不同操作
            if isinstance(e, BadRequestException) or isinstance(e, AppException):
                raise
            raise AppException(f"文件读取失败: {str(e)}")

    @classmethod
    async def write_file(
            cls,
            filepath: str,
            content: str,
            append: bool = False,
            leading_newline: bool = False,
            trailing_newline: bool = False,
            sudo: bool = False,
    ) -> FileWriteResult:
        """根据传递的文件路径+内容向指定文件写入内容"""
        try:
            # 1.组装实际写入的内容
            if leading_newline:
                content = "\n" + content
            if trailing_newline:
                content = content + "\n"

            # 2.判断是否是sudo权限，如果是则先写入临时文件，再以sudo将临时文件落到目标路径
            #    (exec数组传参杜绝shell拼接注入，`--`防止路径以`-`开头被解析为选项)
            if sudo:
                # 3.创建带uuid后缀的临时文件，避免同进程并发写入互相覆盖
                temp_file = os.path.join(
                    tempfile.gettempdir(),
                    f"file_write_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp",
                )

                # 4.创建一个内部函数使用asyncio创建新线程写入数据
                def async_write_temp_file() -> int:
                    with open(temp_file, "w", encoding="utf-8") as f:
                        f.write(content)
                    return len(content.encode("utf-8"))

                # 5.使用asyncio创建子线程并写入
                bytes_written = await asyncio.to_thread(async_write_temp_file)

                try:
                    # 6.以参数数组方式执行sudo写入：
                    #    覆盖用 cp(保留目标属主权限)，追加用 tee -a(从stdin读临时文件)
                    if append:
                        with open(temp_file, "rb") as stdin_file:
                            process = await asyncio.create_subprocess_exec(
                                "sudo", "tee", "-a", "--", filepath,
                                stdin=stdin_file,
                                stdout=asyncio.subprocess.DEVNULL,
                                stderr=asyncio.subprocess.PIPE,
                            )
                    else:
                        process = await asyncio.create_subprocess_exec(
                            "sudo", "cp", "--", temp_file, filepath,
                            stdout=asyncio.subprocess.DEVNULL,
                            stderr=asyncio.subprocess.PIPE,
                        )

                    # 7.等待子进程执行完毕
                    _, stderr = await process.communicate()

                    # 8.检测子进程是否正常执行
                    if process.returncode != 0:
                        raise BadRequestException(f"文件内容写入失败: {stderr.decode(errors='replace')}")
                finally:
                    # 9.无论成败均清除临时文件
                    try:
                        os.unlink(temp_file)
                    except OSError:
                        pass
            else:
                # 11.非sudo使用Python方式写入，先确保文件路径存在
                os.makedirs(os.path.dirname(filepath), exist_ok=True)

                if append:
                    # 12.追加模式: O_APPEND语义下单次write原子生效,直接追加
                    def async_append_file() -> int:
                        with open(filepath, "a", encoding="utf-8") as f:
                            return f.write(content)

                    bytes_written = await asyncio.to_thread(async_append_file)
                else:
                    # 12.覆盖模式: 同目录临时文件+os.replace原子落盘(S1.4),
                    # 避免并发写丢更新与崩溃残留半截文件
                    temp_path = f"{filepath}.tmp_write_{uuid.uuid4().hex[:8]}"

                    def async_atomic_write() -> int:
                        try:
                            with open(temp_path, "w", encoding="utf-8") as f:
                                written = f.write(content)
                                f.flush()
                                os.fsync(f.fileno())
                            os.replace(temp_path, filepath)
                            return written
                        finally:
                            # 异常时清理未落盘的临时文件
                            try:
                                os.unlink(temp_path)
                            except OSError:
                                pass

                    bytes_written = await asyncio.to_thread(async_atomic_write)

            metrics.FILE_OPS_TOTAL.labels(op="write").inc()

            return FileWriteResult(
                filepath=filepath,
                bytes_written=bytes_written,
            )
        except Exception as e:
            # 14.根据不同的错误执行不同的操作
            logger.error(f"Failed to write file content: {str(e)}")
            if isinstance(e, BadRequestException):
                raise
            raise AppException(f"文件内容写入失败: {str(e)}")

    async def replace_in_file(
            self,
            filepath: str,
            old_str: str,
            new_str: str,
            sudo: bool = False,
    ) -> FileReplaceResult:
        """根据传递的数据替换文件内指定的内容"""
        # 1.调用服务获取对应的文件内容
        file_read_result = await self.read_file(filepath=filepath, sudo=sudo, max_length=None)
        content = file_read_result.content

        # 2.计算old_str出现的次数，只有出现次数>0才需要替换
        replaced_count = content.count(old_str)
        if replaced_count == 0:
            return FileReplaceResult(filepath=filepath, replaced_count=replaced_count)

        # 3.替换旧内容
        new_content = content.replace(old_str, new_str)

        # 4.将替换后的新内容写入到文件中
        await self.write_file(
            filepath=filepath,
            content=new_content,
            sudo=sudo,
        )

        return FileReplaceResult(filepath=filepath, replaced_count=replaced_count)

    async def search_in_file(
            self,
            filepath: str,
            regex: str,
            sudo: bool = False,
    ) -> FileSearchResult:
        """根据传递的文件路径+匹配规则查询文件内符合的内容"""
        # 1.调用服务获取对应的文件内容
        file_read_result = await self.read_file(filepath=filepath, sudo=sudo, max_length=None)
        content = file_read_result.content
        metrics.FILE_OPS_TOTAL.labels(op="search").inc()

        # 2.正则长度防护(S1.4): 拒绝超长正则,收敛ReDoS攻击面
        if len(regex) > _MAX_REGEX_LENGTH:
            raise BadRequestException(
                f"正则表达式长度超过上限({_MAX_REGEX_LENGTH}字符),请简化匹配规则"
            )

        # 3.将读取的内容拆分成每一行
        lines = content.splitlines()
        matches = []
        line_numbers = []

        # 4.将外部传递的regex转换为正则
        try:
            pattern = re.compile(regex)
        except Exception as e:
            raise BadRequestException(f"传递正则表达式[{regex}]出错: {str(e)}")

        # 5.创建一个异步函数，使用子线程方式执行避免长时间io阻塞
        #   使用 search 而非 match(S1.4修复): 搜索语义应为行内任意位置命中
        def async_matches():
            nonlocal matches, line_numbers
            for idx, line in enumerate(lines):
                if pattern.search(line):
                    matches.append(line)
                    line_numbers.append(idx)

        # 6.使用asyncio创建子线程并调用
        await asyncio.to_thread(async_matches)

        return FileSearchResult(
            filepath=filepath,
            matches=matches,
            line_numbers=line_numbers,
        )

    @classmethod
    async def find_files(cls, dir_path: str, glob_pattern: str) -> FileFindResult:
        """根据传递的文件夹路径+glob规则查询文件列表

        防护设计：
        1. 路径验证：拒绝从系统目录(/ /proc /sys 等)发起扫描，避免 glob 进入虚拟文件系统挂起
        2. 超时保护：递归搜索(**)15s、非递归搜索30s，避免大目录扫描阻塞会话
        """
        # 1.路径验证：拒绝系统目录扫描
        if _is_forbidden_scan_root(dir_path):
            raise BadRequestException(
                f"禁止扫描系统目录[{dir_path}]，请在工作区目录(如 /home /workspace /sandbox /tmp /root)内搜索"
            )

        # 2.检测下传递进来的目录是否存在
        if not os.path.exists(dir_path):
            raise NotFoundException(f"当前文件夹不存在: {dir_path}")

        # 3.定义一个异步函数使用asyncio子线程运行避免IO阻塞
        def async_glob() -> List[str]:
            search_pattern = os.path.join(dir_path, glob_pattern)
            return glob.glob(search_pattern, recursive=True)

        # 4.创建子线程完成任务，并施加超时保护
        #    递归搜索(** 模式)使用 15s 上限，非递归搜索使用 30s 上限
        #    避免 glob 进入 /proc /sys 或超大目录时无限挂起
        is_recursive = "**" in glob_pattern
        timeout = _RECURSIVE_GLOB_TIMEOUT if is_recursive else _NORMAL_GLOB_TIMEOUT
        try:
            files = await asyncio.wait_for(
                asyncio.to_thread(async_glob),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"find_files timed out (>{timeout}s): dir_path={dir_path}, pattern={glob_pattern}"
            )
            raise AppException(
                f"在[{dir_path}]中搜索[{glob_pattern}]超时(>{timeout}s)，"
                f"请缩小搜索范围或更换为更具体的目录"
            )

        return FileFindResult(dir_path=dir_path, files=files)

    @classmethod
    async def upload_file(cls, file: UploadFile, filepath: str) -> FileUploadResult:
        """根据传递的文件源+路径将文件上传至沙箱"""
        try:
            # 1.定义分块上传，每次只上传8k
            chunk_size = 1024 * 8
            file_size = 0

            # 2.确保上传文件所在的目录存在
            os.makedirs(os.path.dirname(filepath), exist_ok=True)

            # 3.定义一个异步函数用于上传文件避免阻塞进程
            def async_write_file():
                nonlocal file_size
                with open(filepath, "wb") as f:
                    while True:
                        chunk = file.file.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        file_size += len(chunk)

            # 4.使用asyncio子线程完成函数调用
            await asyncio.to_thread(async_write_file)

            return FileUploadResult(
                filepath=filepath,
                file_size=file_size,
                success=True,
            )
        except Exception as e:
            logger.error(f"Failed to upload file to sandbox: {str(e)}")
            raise AppException(f"上传文件到沙箱出错: {str(e)}")

    @classmethod
    async def ensure_file(cls, filepath: str) -> None:
        """传递filepath用于确保当前文件存在"""
        if not os.path.exists(filepath):
            raise NotFoundException(f"该文件不存在: {filepath}")

    @classmethod
    async def check_file_exists(cls, filepath: str) -> FileCheckResult:
        """根据传递的路径判断文件是否存在"""
        return FileCheckResult(
            filepath=filepath,
            exists=os.path.exists(filepath),
        )

    async def delete_file(self, filepath: str) -> FileDeleteResult:
        """根据传递的路径+sudo删除指定文件"""
        # 1.判断文件是否存在
        await self.ensure_file(filepath)

        try:
            # 2.调用命令删除文件
            os.remove(filepath)
            return FileDeleteResult(filepath=filepath, deleted=True)
        except Exception as e:
            logger.error(f"Failed to delete file {filepath}: {str(e)}")
            raise AppException(f"删除文件{filepath}失败: {str(e)}")
