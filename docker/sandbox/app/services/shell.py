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
@Time    : 2025/05/11 23:25

@File    : shell.py
"""
import asyncio
import codecs
import getpass
import logging
import os
import os.path
import re
import shlex
import signal
import socket
import time
import uuid
from typing import Dict, Optional, List

from app.interfaces.errors.exceptions import (
    BadRequestException,
    AppException,
    NotFoundException,
)
from app.models.shell import (
    Shell,
    ConsoleRecord,
    ShellWaitResult,
    ShellWriteResult,
    ShellKillResult, ShellReadResult, ShellExecuteResult,
)
from app.core.config import get_settings
from app.core import metrics

logger = logging.getLogger(__name__)

_TIMEOUT_EXIT_CODE = 124
_TIMEOUT_KILL_EXIT_CODE = 137
_PROCESS_MONITOR_INTERVAL = 10
# timeout -k 宽限期(秒)：TERM 后仍未退出则强杀，与进程组监控形成双保险
_TIMEOUT_KILL_GRACE = 5
# 命令快速完成时等待读取器收尾的时间(秒)：进程结束后管道残留数据有限，应快速到达EOF
_READER_DRAIN_TIMEOUT = 2
# 输出环形截断标记：置于保留内容头部,提示前段输出已丢弃
_OUTPUT_TRUNCATION_MARK = "\n[...输出超长,已丢弃前段,仅保留末尾...]\n"
# Windows 无 SIGKILL 常量，降级为 Process.kill()(等价强杀)
_KILL_SIGNAL = getattr(signal, "SIGKILL", None)


class ShellService:
    """Shell命令服务"""
    active_shells: Dict[str, Shell]

    def __init__(self) -> None:
        self.active_shells = {}
        self._monitor_task: Optional[asyncio.Task] = None

    def _ensure_monitor(self) -> None:
        """确保进程超时监控协程正在运行"""
        if self._monitor_task is not None and not self._monitor_task.done():
            return
        self._monitor_task = asyncio.create_task(self._process_timeout_monitor())
        logger.info("Shell process timeout monitor started")

    @staticmethod
    def _truncate_session_output(shell: Shell) -> None:
        """会话输出环形截断(S1.1): 超限时保留末尾并前置截断标记,防止内存膨胀

        会话总输出与当前控制台记录同步截断;重复触发时旧标记随头部一并丢弃,
        输出长度始终收敛于上限附近。
        """
        max_chars = get_settings().shell_max_session_output
        keep_chars = max_chars - len(_OUTPUT_TRUNCATION_MARK)
        if keep_chars <= 0:
            return
        if len(shell.output) > max_chars:
            shell.output = _OUTPUT_TRUNCATION_MARK + shell.output[-keep_chars:]
        if shell.console_records and len(shell.console_records[-1].output) > max_chars:
            shell.console_records[-1].output = (
                    _OUTPUT_TRUNCATION_MARK + shell.console_records[-1].output[-keep_chars:]
            )

    def _remove_session(self, session_id: str, shell: Shell) -> None:
        """移除会话: 取消读取器任务并从活跃表删除,同步指标水位"""
        self._cancel_reader_task(shell)
        self.active_shells.pop(session_id, None)
        metrics.SHELL_ACTIVE_SESSIONS.set(len(self.active_shells))
        logger.info(f"Shell session reclaimed: {session_id}, remaining active sessions: {len(self.active_shells)}")

    def _find_reusable_session(self) -> Optional[str]:
        """查找可复用的空闲会话: 进程已结束且最久未执行命令的会话id

        容量拒绝时返回给调用方作为明确复用锚点(挤兑事故加固):
        LLM拿到具体id后可直接exec_command复用,而非面对抽象提示
        自行生成新id反复撞墙。无空闲会话返回None。
        """
        finished = [
            (session_id, shell)
            for session_id, shell in self.active_shells.items()
            if shell.process.returncode is not None
        ]
        if not finished:
            return None
        # 按上次命令时间升序,优先释放最早空闲的会话
        session_id, _ = min(finished, key=lambda item: item[1].started_at)
        return session_id

    def _ensure_session_capacity(self, session_id: str) -> None:
        """新建会话前的容量校验(S1.1): 超出上限拒绝并附可复用会话锚点"""
        if session_id in self.active_shells:
            return
        max_sessions = get_settings().shell_max_active_sessions
        if len(self.active_shells) >= max_sessions:
            reusable = self._find_reusable_session()
            if reusable:
                raise BadRequestException(
                    f"活跃Shell会话数已达上限({max_sessions}),"
                    f"请复用空闲会话session_id='{reusable}'重新执行命令"
                    f"(不要生成新的session_id)"
                )
            raise BadRequestException(
                f"活跃Shell会话数已达上限({max_sessions})且无空闲会话,请稍后重试"
            )

    def _append_console_record(self, shell: Shell, record: ConsoleRecord) -> None:
        """追加控制台记录并维持条数上限(S1.1): 超限淘汰最旧记录"""
        shell.console_records.append(record)
        max_records = get_settings().shell_max_console_records
        if len(shell.console_records) > max_records:
            del shell.console_records[:len(shell.console_records) - max_records]

    async def _process_timeout_monitor(self) -> None:
        """后台协程：定期检查所有活跃Shell会话，终止超时进程并回收空闲会话"""
        while True:
            try:
                await asyncio.sleep(_PROCESS_MONITOR_INTERVAL)
                now = time.time()
                expired_sessions = []
                idle_sessions = []

                for session_id, shell in self.active_shells.items():
                    if shell.process.returncode is None:
                        # 进程仍在运行: 记录首次完成时间并检查命令超时
                        if shell.timeout is not None:
                            elapsed = now - shell.started_at
                            if elapsed >= shell.timeout:
                                expired_sessions.append((session_id, shell, elapsed))
                        continue

                    # 进程已结束: 记录完成时间,超时空闲则回收(S1.1)
                    if shell.finished_at is None:
                        shell.finished_at = now
                    if now - shell.finished_at >= get_settings().shell_session_idle_ttl_seconds:
                        idle_sessions.append((session_id, shell))

                for session_id, shell, elapsed in expired_sessions:
                    logger.warning(
                        f"Shell session [{session_id}] process timed out ({elapsed:.0f}s/{shell.timeout}s), terminating"
                    )
                    try:
                        # 以进程组方式终止，避免孙进程(nohup/后台任务)残留为孤儿
                        await self.terminate_process_group(shell.process)

                        timeout_msg = (
                            f"\n[进程超时终止] 命令执行超过{shell.timeout}秒已被系统自动终止。"
                            f"请优化命令或使用timeout参数设置更长的超时时间。\n"
                        )
                        shell.output += timeout_msg
                        if shell.console_records:
                            shell.console_records[-1].output += timeout_msg
                        self._truncate_session_output(shell)
                    except Exception as e:
                        logger.error(f"Failed to terminate timed-out process [{session_id}]: {str(e)}")

                # 空闲会话回收(S1.1): 进程已结束且长时间无新命令,释放内存
                for session_id, shell in idle_sessions:
                    logger.info(f"Shell session [{session_id}] idle timeout, reclaiming")
                    try:
                        self._remove_session(session_id, shell)
                    except Exception as e:
                        logger.error(f"Failed to reclaim idle session [{session_id}]: {str(e)}")

                metrics.SHELL_ACTIVE_SESSIONS.set(len(self.active_shells))

            except asyncio.CancelledError:
                logger.info("Shell process timeout monitor stopped")
                return
            except Exception as e:
                logger.error(f"Shell process timeout monitor error: {str(e)}")

    @classmethod
    def _get_display_path(cls, path: str) -> str:
        """获取显示路径，将~替换成用户主目录"""
        home_dir = os.path.expanduser("~")
        if path.startswith(home_dir):
            return path.replace(home_dir, "~", 1)
        return path

    def _format_ps1(self, exec_dir: str) -> str:
        """格式化命令结构提示"""
        username = getpass.getuser()
        hostname = socket.gethostname()
        display_dir = self._get_display_path(exec_dir)
        return f"{username}@{hostname}:{display_dir} $"

    @classmethod
    async def _create_process(cls, exec_dir: str, command: str) -> asyncio.subprocess.Process:
        """根据传递的执行目录+命令创建一个asyncio管理的子进程

        start_new_session=True 使子进程成为独立会话/进程组 leader(PGID=PID)，
        便于后续对整个进程组(含孙进程)发送终止信号，避免孤儿进程残留。
        """
        logger.debug(f"Creating a child process in directory {exec_dir} with command {command}")
        shell_exec = "/bin/bash"
        return await asyncio.create_subprocess_shell(
            command,
            executable=shell_exec,
            cwd=exec_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.PIPE,
            limit=1024 * 1024,
            start_new_session=True,
        )

    async def _start_output_reader(self, session_id: str, process: asyncio.subprocess.Process) -> None:
        """启动协程以连续读取进程输出并将其存储到会话中"""
        logger.debug(f"Enabling session output reader: {session_id}")
        encoding = "utf-8"
        decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
        shell = self.active_shells.get(session_id)

        while True:
            if process.stdout:
                try:
                    buffer = await process.stdout.read(4096)
                    if not buffer:
                        break
                    output = decoder.decode(buffer, final=False)
                    if shell:
                        shell.output += output
                        if shell.console_records:
                            shell.console_records[-1].output += output
                        # 输出环形截断(S1.1): 防止长任务输出无限累积
                        self._truncate_session_output(shell)
                except Exception as e:
                    logger.error(f"Error while reading process output: {str(e)}")
                    break
            else:
                break

        logger.debug(f"Output reader for session {session_id} has completed")

    def _spawn_output_reader(self, session_id: str, process: asyncio.subprocess.Process) -> asyncio.Task:
        """以后台任务方式启动输出读取器(fire-and-forget)

        修复：原先 `await create_task(reader)` 会等待读取器运行至输出管道EOF，
        导致长命令阻塞整个HTTP请求直至命令结束，read/wait轮询协议失效。
        现改为不阻塞的守护任务，由会话持有引用以便复用/结束时取消。
        """
        shell = self.active_shells.get(session_id)

        async def _reader_safe() -> None:
            try:
                await self._start_output_reader(session_id, process)
            except asyncio.CancelledError:
                logger.debug(f"Session output reader cancelled: {session_id}")
                raise
            except Exception:
                logger.exception(f"Session output reader exited with exception: {session_id}")

        task = asyncio.create_task(_reader_safe(), name=f"shell-reader-{session_id[:8]}")
        if shell is not None:
            shell.reader_task = task
        return task

    @staticmethod
    def _cancel_reader_task(shell: Shell) -> None:
        """取消会话中残留的输出读取器任务，防止旧读取器向新ConsoleRecord写入旧输出"""
        task = shell.reader_task
        if task is not None and not task.done():
            task.cancel()
        shell.reader_task = None

    @classmethod
    async def _drain_reader(cls, shell: Shell, timeout: float = _READER_DRAIN_TIMEOUT) -> None:
        """等待输出读取器收尾(命令已完成的场景)

        进程结束后管道内残留数据有限，读取器会快速到达EOF；
        若孙进程仍持有管道(如nohup后台任务)，超时后放行且不取消读取器。
        """
        task = shell.reader_task
        if task is None or task.done():
            return
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
        except asyncio.TimeoutError:
            logger.debug(f"Timed out waiting for output reader to drain; remaining output will continue to be collected in background")
        except Exception as e:
            logger.warning(f"Exception while waiting for output reader to drain: {str(e)}")

    @classmethod
    def _signal_process_group(cls, process: asyncio.subprocess.Process, sig: int) -> None:
        """向进程组发送信号；非POSIX平台降级为仅信号主进程"""
        if hasattr(os, "killpg") and process.pid:
            # start_new_session 保证 PGID=PID，组内信号可覆盖全部子孙进程
            os.killpg(process.pid, sig)
            return
        if _KILL_SIGNAL is not None and sig == _KILL_SIGNAL:
            process.kill()
        else:
            process.terminate()

    @classmethod
    async def terminate_process_group(
            cls,
            process: asyncio.subprocess.Process,
            grace_seconds: float = 3.0,
    ) -> None:
        """终止进程及其整个进程组：先SIGTERM，宽限期后SIGKILL

        修复：原先仅 terminate/kill 顶层bash，孙进程(nohup/后台任务)会残留为孤儿，
        持续占用容器pids配额。
        """
        if process.returncode is not None:
            return
        # Windows无SIGKILL时仅尝试TERM，失败后走兜底Process.kill()
        signals_to_try = [signal.SIGTERM] if _KILL_SIGNAL is None else [signal.SIGTERM, _KILL_SIGNAL]
        for sig in signals_to_try:
            try:
                cls._signal_process_group(process, sig)
            except ProcessLookupError:
                break
            except OSError as e:
                logger.warning(f"Failed to send signal to process group (pid={process.pid}): {str(e)}")
                break
            try:
                await asyncio.wait_for(process.wait(), timeout=grace_seconds)
                return
            except asyncio.TimeoutError:
                continue
        # 兜底：确保主进程结束并回收
        try:
            process.kill()
            await process.wait()
        except Exception as e:
            logger.warning(f"Failed to force-kill process (pid={process.pid}): {str(e)}")

    @classmethod
    def _remove_ansi_escape_codes(cls, text: str) -> str:
        """从文本中删除ANSI转义字符"""
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return ansi_escape.sub("", text)

    @classmethod
    def create_session_id(cls) -> str:
        """创建会话id"""
        session_id = str(uuid.uuid4())
        logger.info(f"Created a new Shell session ID: {session_id}")
        return session_id

    def _resolve_timeout(self, timeout: Optional[int] = None) -> int:
        """解析超时参数，确保在合法范围内"""
        settings = get_settings()
        default_timeout = settings.shell_default_timeout
        max_timeout = settings.shell_max_timeout

        if timeout is None or timeout <= 0:
            return default_timeout
        return min(timeout, max_timeout)

    def get_console_records(self, session_id: str) -> List[ConsoleRecord]:
        """从指定会话中获取控制台记录"""
        logger.debug(f"Fetching console records of Shell session: {session_id}")
        if session_id not in self.active_shells:
            logger.error(f"Shell session does not exist: {session_id}")
            raise NotFoundException(f"Shell会话不存在: {session_id}")

        console_records = self.active_shells[session_id].console_records
        clean_console_records = []

        for console_record in console_records:
            clean_console_records.append(ConsoleRecord(
                ps1=console_record.ps1,
                command=console_record.command,
                output=self._remove_ansi_escape_codes(console_record.output),
            ))

        return clean_console_records

    async def wait_process(self, session_id: str, seconds: Optional[int] = None) -> ShellWaitResult:
        """传递会话id+时间，等待子进程结束"""
        logger.debug(f"Waiting for process in Shell session: {session_id}, timeout: {seconds}s")
        if session_id not in self.active_shells:
            logger.error(f"Shell session does not exist: {session_id}")
            raise NotFoundException(f"Shell会话不存在: {session_id}")

        shell = self.active_shells[session_id]
        process = shell.process

        try:
            seconds = 60 if seconds is None or seconds <= 0 else seconds
            await asyncio.wait_for(process.wait(), timeout=seconds)

            logger.info(f"Process completed, return code: {process.returncode}")

            if process.returncode == _TIMEOUT_EXIT_CODE:
                timeout_msg = (
                    f"\n[命令超时] 命令因超时被终止(退出码124)，"
                    f"请优化命令执行效率或通过timeout参数设置更长的超时时间。\n"
                )
                shell.output += timeout_msg
                if shell.console_records:
                    shell.console_records[-1].output += timeout_msg
                self._truncate_session_output(shell)

            return ShellWaitResult(returncode=process.returncode)
        except asyncio.TimeoutError:
            logger.warning(f"Timed out waiting for Shell session process: {seconds}s")
            raise BadRequestException(f"Shell会话进程等待超时: {seconds}s")
        except Exception as e:
            logger.error(f"Error while waiting for Shell session process: {str(e)}")
            raise AppException(f"Shell会话进程等待过程出错: {str(e)}")

    async def read_shell_output(
            self,
            session_id: str,
            console: bool = False,
            offset: Optional[int] = None,
    ) -> ShellReadResult:
        """根据传递的会话id+控制台标识+游标获取Shell命令结果

        增量游标(S1.2): 传递上次响应的 output_length 作为 offset,
        仅返回该位置之后的新增输出,避免轮询场景全量传输;
        未传或越界时返回全量(兼容既有调用方)。
        """
        logger.debug(f"Viewing Shell session content: {session_id}, offset: {offset}")
        if session_id not in self.active_shells:
            logger.error(f"Shell session does not exist: {session_id}")
            raise NotFoundException(f"Shell会话不存在: {session_id}")

        shell = self.active_shells[session_id]

        raw_output = shell.output
        clean_output = self._remove_ansi_escape_codes(raw_output)
        output_length = len(clean_output)

        if offset is not None and 0 <= offset <= output_length:
            clean_output = clean_output[offset:]

        if console:
            console_records = self.get_console_records(session_id)
        else:
            console_records = []

        return ShellReadResult(
            session_id=session_id,
            output=clean_output,
            console_records=console_records,
            output_length=output_length,
        )

    async def exec_command(
            self,
            session_id: str,
            exec_dir: Optional[str],
            command: str,
            timeout: Optional[int] = None,
    ) -> ShellExecuteResult:
        """传递会话id+执行目录+命令在沙箱中执行后返回"""
        logger.info(f"Executing command in session {session_id}: {command}, timeout: {timeout}s")
        if not exec_dir or exec_dir == "":
            exec_dir = os.path.expanduser("~")
        if not os.path.exists(exec_dir):
            logger.error(f"Current directory does not exist: {exec_dir}")
            raise BadRequestException(f"当前目录不存在: {exec_dir}")

        resolved_timeout = self._resolve_timeout(timeout)

        # 会话容量校验(S1.1): 参数校验阶段执行,保持400语义(不被兜底except重包装为500)
        self._ensure_session_capacity(session_id)

        try:
            ps1 = self._format_ps1(exec_dir)

            # timeout -k：外部TERM超时后{-k}秒强杀；配合start_new_session进程组监控形成双保险
            wrapped_command = f"timeout -k {_TIMEOUT_KILL_GRACE} {resolved_timeout} bash -c {shlex.quote(command)}"

            metrics.SHELL_EXEC_TOTAL.inc()

            if session_id not in self.active_shells:
                logger.debug(f"Creating a new Shell session: {session_id}")
                process = await self._create_process(exec_dir, wrapped_command)
                self.active_shells[session_id] = Shell(
                    process=process,
                    exec_dir=exec_dir,
                    output="",
                    console_records=[ConsoleRecord(ps1=ps1, command=command, output="")],
                    started_at=time.time(),
                    timeout=resolved_timeout,
                )

                self._spawn_output_reader(session_id, process)
            else:
                logger.debug(f"Using existing Shell session: {session_id}")
                shell = self.active_shells[session_id]
                old_process = shell.process

                # 先取消旧读取器，防止其向新ConsoleRecord写入旧输出
                self._cancel_reader_task(shell)

                if old_process.returncode is None:
                    logger.debug(f"Terminating previous process in session: {session_id}")
                    try:
                        await self.terminate_process_group(old_process, grace_seconds=1)
                    except Exception as e:
                        logger.warning(f"Failed to terminate old process in session [{session_id}]: {str(e)}")

                process = await self._create_process(exec_dir, wrapped_command)

                shell.process = process
                shell.exec_dir = exec_dir
                shell.output = ""
                # 控制台记录带上限追加(S1.1) + 重置空闲计时
                self._append_console_record(shell, ConsoleRecord(ps1=ps1, command=command, output=""))
                shell.started_at = time.time()
                shell.timeout = resolved_timeout
                shell.finished_at = None

                self._spawn_output_reader(session_id, process)

            metrics.SHELL_ACTIVE_SESSIONS.set(len(self.active_shells))
            self._ensure_monitor()

            try:
                logger.debug(f"Waiting for process in session to complete: {session_id}")
                wait_result = await self.wait_process(session_id, seconds=5)

                if wait_result.returncode is not None:
                    logger.debug(f"Shell session process finished, code: {wait_result.returncode}")
                    # 等待读取器采集完管道内残留输出，保证completed结果完整
                    await self._drain_reader(self.active_shells[session_id])
                    view_result = await self.read_shell_output(session_id)

                    return ShellExecuteResult(
                        session_id=session_id,
                        command=command,
                        status="completed",
                        returncode=wait_result.returncode,
                        output=view_result.output,
                    )
            except BadRequestException as _:
                logger.warning(f"Process still running after session timeout: {session_id}")
                pass
            except Exception as e:
                logger.warning(f"Exception occurred while waiting for process: {str(e)}")
                pass

            return ShellExecuteResult(
                session_id=session_id,
                command=command,
                status="running",
            )
        except Exception as e:
            logger.error(f"Command execution failed: {str(e)}", exc_info=True)
            raise AppException(
                msg=f"命令执行失败: {str(e)}",
                data={"session_id": session_id, "command": command}
            )

    async def write_shell_input(
            self,
            session_id: str,
            input_text: str,
            press_enter: bool
    ) -> ShellWriteResult:
        """根据传递的数据向指定子进程写入数据"""
        logger.debug(f"Writing to child process in Shell session: {session_id}, press enter: {press_enter}")
        if session_id not in self.active_shells:
            logger.error(f"Shell session does not exist: {session_id}")
            raise NotFoundException(f"Shell会话不存在: {session_id}")

        shell = self.active_shells[session_id]
        process = shell.process

        try:
            if process.returncode is not None:
                logger.error(f"Child process has finished, cannot write input: {session_id}")
                raise BadRequestException("子进程已结束, 无法写入输入")

            encoding = "utf-8"
            line_ending = "\n"

            text_to_send = input_text
            if press_enter:
                text_to_send += line_ending

            input_data = text_to_send.encode(encoding)

            log_text = input_text + ("\n" if press_enter else "")
            shell.output += log_text
            if shell.console_records:
                shell.console_records[-1].output += log_text
            self._truncate_session_output(shell)

            process.stdin.write(input_data)
            await process.stdin.drain()

            logger.info("Successfully wrote data to child process")
            return ShellWriteResult(status="success")
        except UnicodeError as e:
            logger.error(f"Encoding error: {str(e)}")
            raise AppException(f"编码错误: {str(e)}")
        except Exception as e:
            logger.error(f"Failed to write data to child process: {str(e)}")
            raise AppException(f"向子进程写入数据出错: {str(e)}")

    async def kill_process(self, session_id: str) -> ShellKillResult:
        """根据传递的Shell会话id关闭对应进程"""
        logger.debug(f"Terminating process in session: {session_id}")
        if session_id not in self.active_shells:
            logger.error(f"Shell session does not exist: {session_id}")
            raise NotFoundException(f"Shell会话不存在: {session_id}")

        shell = self.active_shells[session_id]
        process = shell.process

        try:
            if process.returncode is None:
                logger.info(f"Attempting graceful process group termination: {session_id}")
                await self.terminate_process_group(process)

                # 进程组终止后returncode理论必已就绪，兜底返回SIGKILL约定值
                returncode = process.returncode
                if returncode is None:
                    returncode = -_TIMEOUT_KILL_EXIT_CODE

                logger.info(f"Process terminated, return code: {returncode}")
                return ShellKillResult(status="terminated", returncode=returncode)
            else:
                logger.info(f"Process terminated, return code: {process.returncode}")
                return ShellKillResult(status="already_terminated", returncode=process.returncode)
        except Exception as e:
            logger.error(f"Failed to close process: {str(e)}", exc_info=True)
            raise AppException(f"关闭进程失败: {str(e)}")
