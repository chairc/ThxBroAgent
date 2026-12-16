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

"""本地节点工具包: Agent会话内操作用户桌面(local_node执行面)

设计思路(对齐 SessionRecallTool 模式):
1.工具为会话级实例, 构造时绑定LocalNodeSandbox(该用户当前在线节点);
2.装配时按节点在线与否决定注入——离线用户工具列表零变化;
3.节点执行的全部防线(授权目录/命令审批/高危拦截)在桌面连接器侧,
   工具description明示"命令将在用户本机执行"供Planner正确路由任务;
4.local_file_search(P3索引域): 授权目录文件检索——索引与检索全程
   本机完成, 仅命中元数据回传(v3铁律: TB级内容零字节过隧道)。
5.交付方式按会话客户端来源分流(AP): 桌面会话=local_open_file本地
   打开/预览(原模式, 不经OSS); web会话=local_upload_file上传OSS会话附件。
6.结构化负载契约(BD): @app-fs回传JSON(upload的b64/list的entries)须从
   result.data.output全量解析——exec_command的message截尾仅面向上下文展示。
7.local_read_file分页(BE): 正文按offset/max_chars开窗返回+续读游标, 对齐
   description承诺的可读范围(节点单文件上限32KB不变, 协议零变更)。
"""
import base64
import json
import logging
from typing import TYPE_CHECKING, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    # 领域工具不运行时依赖infrastructure(分层红线), 仅类型标注引用(鸭子类型)
    from app.domain.ports.sandbox.sandbox import Sandbox

logger = logging.getLogger(__name__)

# 检索超时(索引轻量, 短超时快速失败)
_SEARCH_TIMEOUT_SECONDS = 30

# AP交付路由: 交付工具按会话来源裁剪——桌面隐藏upload(不经OSS, 本地打开交付),
# web隐藏open(用户远程, 在其本机弹窗无意义); 其余工具两来源全量可见
_ORIGIN_HIDDEN_TOOLS = {
    "desktop": ("local_upload_file",),
    "web": ("local_open_file",),
}

# BE/BG: @app-fs节点侧友好错误前缀(与app_node.handle_fs_op逐字对齐)——
# read命中即按错误透传; upload命中则透传原文但success=False(BG: 会话09adcb2a
# 实证"拒绝"类错误若success=True, LLM误信已交付且前端卡片误出)。正文恰好以
# 这些字面开头属极端构造, 影响仅为该文件首读回显错误文案, 续读offset仍可取正文
_NODE_ERROR_PREFIXES = (
    "文件不存在:", "文件超过", "文件非UTF-8文本", "拒绝:", "用法:",
)


def _build_no_hit_guidance(query: str, stats: dict) -> str:
    """空命中引导文案(S1.3): 按索引健康度区分"索引空/过旧"与"授权目录内确实无此文件"

    索引空(files=0)或无构建时间→强引导添加授权目录; 有索引无命中→普通未命中+扩展词建议。
    """
    files = int(stats.get("files") or 0)
    built_at = stats.get("built_at")
    base = pick_localized(
        f"未在用户本机授权目录中检索到[{query}]的匹配文件。",
        f"No matching file for [{query}] was found in the user's authorized local directories.",
        active_language(),
    )
    if files <= 0 or not built_at:
        return pick_localized(
            f"{base}当前文件索引为空(共{files}个文件, 尚未构建), "
            "建议: ①先用rebuild=true重建索引重试; ②若重建后仍无命中, "
            "目标文件很可能不在已授权目录内——应向用户说明并建议其"
            "在桌面客户端『连接器面板』中添加文件所在目录后重试。",
            f"{base} The file index is currently empty ({files} files, not built yet). "
            f"Suggestions: (1) rebuild the index with rebuild=true and retry; (2) if it still "
            f"misses, the target file is probably outside the authorized directories — tell the "
            f"user and suggest adding its folder in the desktop client's Connector panel, then retry.",
            active_language(),
        )
    return pick_localized(
        f"{base}索引健康(共{files}个文件, 最近构建{built_at}), "
        "授权目录内确实无此文件。建议: ①更换更短的关键词重试"
        "(如仅用文件名核心词); ②若确认文件存在, 提示用户其在桌面客户端"
        "添加文件所在目录后重试。",
        f"{base} The index is healthy ({files} files, last built {built_at}), so the file truly "
        f"is not in the authorized directories. Suggestions: (1) retry with shorter keywords "
        f"(e.g. only the core file name); (2) if the file does exist, tell the user to add its "
        f"folder in the desktop client, then retry.",
        active_language(),
    )


class LocalShellTool(BaseTool):
    """本地节点工具包: 用户本机命令执行与文件检索"""
    name: str = "local_shell"

    def __init__(
            self, sandbox: "Sandbox", delivery=None, client_origin: str = "web",
    ) -> None:
        """delivery(AN): 本机文件→会话附件交付回调, 装配侧注入(依赖倒置,
        领域层零infrastructure依赖)——async (filename, data, source_path) -> dict,
        负责OSS上传+session.files登记; None=未注入(交付工具明确报不支持)。
        client_origin(AP): 会话客户端来源(desktop=桌面客户端壳/web=浏览器,
        装配侧按桌面客户端UA标记识别)——驱动交付方式路由与工具集裁剪:
        桌面=local_open_file本地打开(不经OSS), web=local_upload_file上传。
        """
        super().__init__()
        self._sandbox = sandbox
        self._delivery = delivery
        self.client_origin = client_origin if client_origin in ("desktop", "web") else "web"

    def get_dirs_hint(self) -> Optional[str]:
        """授权目录清单提示(C2目录hint, 85aba594实证: Agent不知授权范围只能盲试)

        AM: 用effective_dirs(会话工作空间收窄后的可见目录)——hint与帧级
        收窄同语义, 防止Agent被全量清单诱导先查作用域外目录(必然被拒)。

        Returns:
            目录清单文本; 无可见目录时返回None(零注入)
        """
        dirs = self._sandbox.effective_dirs
        if not dirs:
            return None
        listing = "\n".join(f"- {d}" for d in dirs[:10])
        more = f"\n(另有{len(dirs) - 10}个目录未列出)" if len(dirs) > 10 else ""
        scope_note = ("(本会话工作空间已限定为以上目录, 勿访问其他授权目录)"
                      if self._sandbox.scoped else "")
        return f"用户本机授权目录清单{scope_note}:\n{listing}{more}"

    def get_tools(self, language: Optional[str] = None) -> list:
        """按会话来源裁剪交付工具(AP): 路由收敛在装配侧, LLM只见可用交付方式

        桌面隐藏local_upload_file(交付不经OSS), web隐藏local_open_file
        (用户远程时在其本机弹窗无意义); 非法来源值按web兜底。

        Args:
            language: 工作语言；透传给基类选择中英 schema
        """
        hidden = _ORIGIN_HIDDEN_TOOLS.get(
            self.client_origin, _ORIGIN_HIDDEN_TOOLS["web"],
        )
        return [
            t for t in super().get_tools(language)
            if t["function"]["name"] not in hidden
        ]

    @tool(
        name="local_shell_execute",
        description=(
            "在用户本机(其个人电脑)执行Shell/命令行命令。"
            "适用场景: 操作用户本地文件、调用其已安装的软件或本机硬件——这些能力云端沙箱不具备。"
            "命令将在用户桌面执行并可能需要用户在本地客户端确认; 目录仅限用户预先授权的范围"
            "(授权目录清单见[执行面更新]提示, 会话可能进一步限定工作空间)。"
            "护栏: ①禁止无预算的全盘递归遍历(dir /s、Get-ChildItem -Recurse根盘、"
            "where /r盘符均属此类)——网络盘/大容量盘全扫必超时且阻塞后续命令;"
            "②文件检索优先用local_file_search, shell检索必须限定具体目录;"
            "③扫描类命令显式传timeout(建议≤120秒)并按目录分片执行,"
            "超时后应改用更小范围而非原样重试。"
            "通用任务(文档生成/数据处理/浏览器自动化)仍应使用云端shell_execute, 仅本地专属任务使用本工具。"
        ),
        parameters={
            "command": {
                "type": "string",
                "description": "要执行的命令(在用户本机的授权目录内运行, 支持cmd/PowerShell语法)",
            },
            "exec_dir": {
                "type": "string",
                "description": "(可选)工作目录(必须在用户授权目录内), 省略时使用其默认授权目录",
            },
            "timeout": {
                "type": "integer",
                "description": "(可选)超时秒数, 默认300",
            },
        },
        required=["command"],
    )
    async def local_shell_execute(
            self,
            command: str,
            exec_dir: Optional[str] = None,
            timeout: Optional[int] = None,
    ) -> ToolResult:
        """在用户本机执行命令

        Args:
            command: 命令文本
            exec_dir: 执行目录
            timeout: 超时秒数

        Returns:
            ToolResult: 命令输出
        """
        if not command or not command.strip():
            return ToolResult(success=False, message=pick_localized(
                "命令不能为空", "Command cannot be empty", active_language(),
            ))
        session_id = "local_node"  # 本地节点无会话语义, 固定标识供日志追踪
        result = await self._sandbox.exec_command(
            session_id, exec_dir or ".", command, timeout,
        )
        return result

    @tool(
        name="local_open_app",
        description=(
            "打开用户本机已安装的应用(如飞书/微信/企业微信/钉钉/QQ音乐/浏览器等)。"
            "适用场景: 用户要求'打开XX应用/软件'——本工具为白名单受限启动器, "
            "一次调用即启动, 无需检索安装路径、无需命令审批。"
            "受支持别名: feishu(飞书)/lark/wechat(微信)/wxwork(企业微信)/"
            "dingtalk(钉钉)/qq/qqmusic(QQ音乐)/chrome/edge/explorer/notepad/calc; "
            "未安装时返回友好提示。打开本机应用一律优先本工具, 勿用local_shell_execute拼接启动命令。"
        ),
        parameters={
            "app": {
                "type": "string",
                "description": "应用别名(小写, 如 feishu/chrome/wechat)",
            },
        },
        required=["app"],
    )
    async def local_open_app(self, app: str) -> ToolResult:
        """打开用户本机应用

        Args:
            app: 应用别名

        Returns:
            ToolResult: 启动结果
        """
        alias = (app or "").strip().lower()
        if not alias:
            return ToolResult(success=False, message=pick_localized(
                "应用别名不能为空", "App alias cannot be empty", active_language(),
            ))
        result = await self._sandbox.exec_command(
            "local_node", ".", f"@main-app open {alias}", 30,
        )
        if not result.success:
            return result
        return ToolResult(success=True, message=result.message or pick_localized(
            "已请求启动。", "Launch requested.", active_language(),
        ))

    @tool(
        name="local_list_dir",
        description=(
            "列出用户本机授权目录内某目录的文件清单(名称/大小/修改时间/是否目录, 上限200条)。"
            "适用场景: 查看用户本机某文件夹内容——比shell的dir/ls返回结构化且零审批。"
            "路径必须在授权目录内(清单见[执行面更新]提示)。"
        ),
        parameters={
            "path": {
                "type": "string",
                "description": "目录绝对路径(须在授权目录内)",
            },
        },
        required=["path"],
    )
    async def local_list_dir(self, path: str) -> ToolResult:
        """列出用户本机目录内容

        Args:
            path: 目录路径

        Returns:
            ToolResult: 目录内容
        """
        target = (path or "").strip()
        if not target:
            return ToolResult(success=False, message=pick_localized(
                "目录路径不能为空", "Directory path cannot be empty", active_language(),
            ))
        if '"' in target:
            return ToolResult(success=False, message=pick_localized(
                "路径不能包含双引号", "The path cannot contain double quotes", active_language(),
            ))
        result = await self._sandbox.exec_command(
            "local_node", ".", f'@app-fs list "{target}"', 30,
        )
        if not result.success:
            return result
        try:
            # BD: 从data.output全量解析(同local_upload_file契约)——大目录JSON
            # 超message截尾上限时, 从message解析必失败致碎片透传(062a4d39实证)
            payload = json.loads(
                (result.data or {}).get("output") or result.message or "{}",
            )
        except json.JSONDecodeError:
            return result  # 节点侧错误提示原文透传
        entries = payload.get("entries", [])
        language = active_language()
        lines = [pick_localized(
            f"目录[{payload.get('dir', target)}]共{payload.get('total', 0)}项:",
            f"Directory [{payload.get('dir', target)}] has {payload.get('total', 0)} entries:",
            language,
        )]
        for e in entries:
            flag = pick_localized(
                "目录" if e.get("is_dir") else "文件",
                "dir" if e.get("is_dir") else "file",
                language,
            )
            lines.append(
                f"- [{flag}] {e.get('name')} ({e.get('size')} bytes, {e.get('mtime')})"
                if language not in (None, "zh")
                else f"- [{flag}] {e.get('name')} ({e.get('size')}字节, {e.get('mtime')})"
            )
        return ToolResult(
            success=True,
            message="\n".join(lines),
            data={"dir": payload.get("dir"), "entries": entries},
        )

    @tool(
        name="local_read_file",
        description=(
            "读取用户本机授权目录内的文本文件内容(UTF-8, 单文件上限32KB, 二进制/超限会明确提示)。"
            "默认从头返回前4000字符; 文件更长时结果会标注总字符数与续读offset——"
            "用offset参数继续读取后续片段即可, 勿试图一次取全文。"
            "适用场景: 查看用户本机配置/代码/文档等文本内容——零审批。"
        ),
        parameters={
            "path": {
                "type": "string",
                "description": "文件绝对路径(须在授权目录内)",
            },
            "offset": {
                "type": "integer",
                "description": "(可选)起始字符位置(0起, 默认0), 续读上一片段的next_offset即可",
            },
            "max_chars": {
                "type": "integer",
                "description": "(可选)本次最多返回的字符数(默认4000, 上限16000)",
            },
        },
        required=["path"],
    )
    async def local_read_file(
            self, path: str, offset: int = 0, max_chars: int = 4000,
    ) -> ToolResult:
        """读取用户本机文本文件

        Args:
            path: 文件路径
            offset: 起始字符偏移
            max_chars: 最大读取字符数

        Returns:
            ToolResult: 文件内容
        """
        target = (path or "").strip()
        if not target:
            return ToolResult(success=False, message=pick_localized(
                "文件路径不能为空", "File path cannot be empty", active_language(),
            ))
        if '"' in target:
            return ToolResult(success=False, message=pick_localized(
                "路径不能包含双引号", "The path cannot contain double quotes", active_language(),
            ))
        if offset < 0:
            return ToolResult(success=False, message=pick_localized(
                "offset不能为负数", "offset cannot be negative", active_language(),
            ))
        window = min(max(int(max_chars), 1000), 16000)
        result = await self._sandbox.exec_command(
            "local_node", ".", f'@app-fs read "{target}"', 30,
        )
        if not result.success:
            return result
        content = (result.data or {}).get("output")
        if content is None:
            content = result.message or ""
        if content.startswith(_NODE_ERROR_PREFIXES):
            return result  # 节点侧友好错误原文透传(不存在/超限/非UTF-8)
        total = len(content)
        language = active_language()
        if offset >= total:
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"[文件共{total}字符, offset={offset}已到文件末尾, 无更多内容]",
                    f"[File has {total} chars; offset={offset} is at end of file, no more content]",
                    language,
                ),
                data={"path": target, "total_chars": total, "offset": offset,
                      "next_offset": None, "truncated": False},
            )
        chunk = content[offset:offset + window]
        end = offset + len(chunk)
        more = end < total
        if language in (None, "zh"):
            marker = (
                f"\n\n[文件共{total}字符, 当前显示第{offset}-{end - 1}字符; "
                + (f"继续读取请传 offset={end}]" if more else "已到文件末尾]")
            )
        else:
            marker = (
                f"\n\n[File has {total} chars; showing chars {offset}-{end - 1}; "
                + (f"pass offset={end} to continue]" if more else "end of file]")
            )
        return ToolResult(
            success=True,
            message=chunk + marker,
            data={"path": target, "total_chars": total, "offset": offset,
                  "next_offset": end if more else None, "truncated": more},
        )

    @tool(
        name="local_write_file",
        description=(
            "写入用户本机授权目录内的文件(UTF-8文本, 上限512KB, 覆盖写, 父目录须已存在)。"
            "适用场景: 在用户本机创建/更新文本文件(笔记/脚本/配置等)。"
            "写操作需通过节点审批(会话选自动执行时免弹窗)。"
        ),
        parameters={
            "path": {
                "type": "string",
                "description": "目标文件绝对路径(父目录须在授权目录内且已存在)",
            },
            "content": {
                "type": "string",
                "description": "文件全文内容(UTF-8文本)",
            },
        },
        required=["path", "content"],
    )
    async def local_write_file(self, path: str, content: str) -> ToolResult:
        """写入用户本机文件

        Args:
            path: 文件路径
            content: 写入内容

        Returns:
            ToolResult: 写入结果
        """
        target = (path or "").strip()
        if not target:
            return ToolResult(success=False, message=pick_localized(
                "文件路径不能为空", "File path cannot be empty", active_language(),
            ))
        if '"' in target:
            return ToolResult(success=False, message=pick_localized(
                "路径不能包含双引号", "The path cannot contain double quotes", active_language(),
            ))
        encoded = base64.b64encode((content or "").encode("utf-8")).decode("ascii")
        return await self._sandbox.exec_command(
            "local_node", ".", f'@app-fs write "{target}" {encoded}', 60,
        )

    @tool(
        name="local_open_file",
        description=(
            "用系统默认程序打开用户本机的文件(PDF/图片/Word等将在用户桌面弹出展示)。"
            "适用场景: 桌面客户端会话中用户要求'打开/给我看看/交付XX文件'——"
            "这是桌面会话的本机文件交付方式(不经过OSS上传, 文件直接在用户桌面展示)。"
            "路径须在授权目录内(清单见[执行面更新]提示); "
            "打开操作经节点审批(会话选自动执行时免弹窗)。"
        ),
        parameters={
            "path": {
                "type": "string",
                "description": "文件绝对路径(须在授权目录内)",
            },
        },
        required=["path"],
    )
    async def local_open_file(self, path: str) -> ToolResult:
        """打开用户本机文件

        Args:
            path: 文件路径

        Returns:
            ToolResult: 打开结果
        """
        if self.client_origin != "desktop":
            # AP: web会话用户远程, 在其本机弹窗无意义——引导走OSS会话附件
            return ToolResult(
                success=False,
                message=pick_localized(
                    "仅桌面客户端会话支持本地打开交付; "
                    "网页端会话请用local_upload_file上传为会话附件。",
                    "Local open-delivery is only available in desktop client sessions; "
                    "in web sessions use local_upload_file to upload it as a session attachment.",
                    active_language(),
                ),
            )
        target = (path or "").strip()
        if not target:
            return ToolResult(success=False, message=pick_localized(
                "文件路径不能为空", "File path cannot be empty", active_language(),
            ))
        if '"' in target:
            return ToolResult(success=False, message=pick_localized(
                "路径不能包含双引号", "The path cannot contain double quotes", active_language(),
            ))
        # start首参数空标题为Windows语法要求(防带引号路径被误认窗口标题);
        # 打开类命令节点侧即时返回, 短超时快速失败
        return await self._sandbox.exec_command(
            "local_node", ".", f'start "" "{target}"', 30,
        )

    @tool(
        name="local_upload_file",
        description=(
            "将用户本机的文件上传为会话附件交付(用户可在会话文件列表直接下载)。"
            "适用场景: 用户要求'把XX文件发给我/交付/传上来/发到会话里'——"
            "本机授权目录内的文件一经上传即成为会话正式交付物。"
            "上限6MB(超限会明确提示); 路径须在授权目录(本会话工作空间)内。"
            "本工具只读源文件不改动; 交付大文件或整个目录时应向用户说明改用本机操作。"
        ),
        parameters={
            "path": {
                "type": "string",
                "description": "本机文件绝对路径(须在授权目录内)",
            },
        },
        required=["path"],
    )
    async def local_upload_file(self, path: str) -> ToolResult:
        """把本机文件上传为会话附件

        Args:
            path: 文件路径

        Returns:
            ToolResult: 上传结果
        """
        target = (path or "").strip()
        if not target:
            return ToolResult(success=False, message=pick_localized(
                "文件路径不能为空", "File path cannot be empty", active_language(),
            ))
        if '"' in target:
            return ToolResult(success=False, message=pick_localized(
                "路径不能包含双引号", "The path cannot contain double quotes", active_language(),
            ))
        if self._delivery is None:
            if self.client_origin == "desktop":
                # AP: 桌面会话交付不经OSS(工具集已裁剪, 此为幻觉调用兜底)
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        "桌面客户端会话的文件交付不经过OSS上传: "
                        "请改用local_open_file打开文件(在用户桌面直接展示)"
                        "或local_read_file预览文本内容, 并告知用户文件路径。",
                        "Desktop client sessions do not deliver files through OSS upload: use "
                        "local_open_file to open the file (shown directly on the user's desktop) "
                        "or local_read_file to preview text, and tell the user the file path.",
                        active_language(),
                    ),
                )
            return ToolResult(success=False, message=pick_localized(
                "当前环境未配置会话附件交付能力",
                "Session attachment delivery is not configured in this environment",
                active_language(),
            ))
        result = await self._sandbox.exec_command(
            "local_node", ".", f'@app-fs upload "{target}"', 120,
        )
        if not result.success:
            return result
        # BD(062a4d39实证): 负载从data.output全量解析——exec_command为上下文治理
        # 将message截尾至4000字符, >2.9KB文件的b64尾部非合法JSON, 从message解析
        # 必然失败→交付静默丢失且原始b64漏入LLM上下文(旧实现即此缺陷)
        raw_output = (result.data or {}).get("output") or result.message or ""
        try:
            payload = json.loads(raw_output)
            data = base64.b64decode(payload["b64"], validate=True)
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            # AO(47301163实证): 旧版节点(0.3.20-)无upload原语, 返回"未知操作"
            # 原文——映射为升级引导, 防Agent误读后重蹈自建通道即兴传输
            node_reply = result.message or ""
            if "未知操作" in node_reply or "未知操作" in raw_output:
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        "当前桌面连接器版本过旧, 不支持本机文件交付"
                        f"(节点返回: {node_reply[:120]})。"
                        "请向用户说明需升级桌面连接器至0.3.21+后重试。",
                        "The desktop connector is too old to support local file delivery "
                        f"(node response: {node_reply[:120]}). Ask the user to upgrade the desktop "
                        "connector to 0.3.21+ and retry.",
                        active_language(),
                    ),
                )
            # 节点侧友好错误(超限/不存在/拒绝)为短原文且未被截断——原文透传但
            # success=False(BG: 交付未发生, 防LLM误信已交付/前端卡片误出);
            # 超长非JSON输出(截断损坏的b64负载)映射为结构化错误并剥离原文,
            # 防base64噪声污染LLM上下文与会话事件存储
            if node_reply and node_reply == raw_output:
                if raw_output.startswith(_NODE_ERROR_PREFIXES):
                    return ToolResult(success=False, message=raw_output)
                return result
            return ToolResult(
                success=False,
                message=pick_localized(
                    "本机文件回传内容异常(无法解析节点响应), 交付未完成。"
                    f"节点响应片段: {raw_output[:120]}",
                    "Local file return payload is invalid (cannot parse the node response); "
                    f"delivery did not complete. Node response excerpt: {raw_output[:120]}",
                    active_language(),
                ),
            )
        declared_size = payload.get("size") or 0
        if not isinstance(declared_size, int) or declared_size != len(data):
            # BD: 声明字节数与解码实得不符=回传损坏, 明确失败防半截文件入库OSS
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"本机文件回传校验失败(节点声明{declared_size}字节, "
                    f"实得{len(data)}字节), 请重试交付。",
                    f"Local file return verification failed (node declared {declared_size} bytes, "
                    f"received {len(data)} bytes); retry the delivery.",
                    active_language(),
                ),
            )
        try:
            delivery_info = await self._delivery(
                payload.get("name", "file"), data, payload.get("path", target),
            )
        except Exception as e:
            return ToolResult(success=False, message=pick_localized(
                f"文件上传交付失败: {e}",
                f"File upload delivery failed: {e}",
                active_language(),
            ))
        return ToolResult(
            success=True,
            message=pick_localized(
                f"已交付[{payload.get('name')}]({len(data)}字节)为会话附件, "
                "用户可在会话文件列表下载。",
                f"Delivered [{payload.get('name')}] ({len(data)} bytes) as a session attachment; "
                "the user can download it from the session file list.",
                active_language(),
            ),
            data=delivery_info,
        )

    @tool(
        name="local_file_search",
        description=(
            "检索用户本机授权目录内的文件(按文件名匹配, 支持中文)。"
            "适用场景: 用户说'在我电脑里/某个文件夹里找XX文件'类需求。"
            "若首次检索无结果或结果过旧, 可先用rebuild=true重建索引(首次较慢, "
            "之后为增量秒级); 返回命中文件的路径/大小/修改时间。"
            "注意: 索引仅覆盖授权目录——用户指明的位置(如桌面/下载/微信目录)"
            "不在授权目录内时, 勿依赖本工具空试, 应改用local_shell_execute"
            "直接在该位置内检索。"
        ),
        parameters={
            "query": {
                "type": "string",
                "description": "检索词(文件名关键词, 中文直接输入)",
            },
            "rebuild": {
                "type": "boolean",
                "description": "(可选)检索前重建索引(默认false直接检索)",
            },
        },
        required=["query"],
    )
    async def local_file_search(self, query: str, rebuild: bool = False) -> ToolResult:
        """检索用户本机授权目录下的文件

        Args:
            query: 检索词
            rebuild: 是否重建本机索引

        Returns:
            ToolResult: 检索结果
        """
        if not query or not query.strip():
            return ToolResult(success=False, message=pick_localized(
                "检索词不能为空", "Search keywords cannot be empty", active_language(),
            ))

        if rebuild:
            rebuild_result = await self._sandbox.exec_command(
                "local_node", ".", "@app-index build", _SEARCH_TIMEOUT_SECONDS * 10,
            )
            if not rebuild_result.success:
                return rebuild_result

        result = await self._sandbox.exec_command(
            "local_node", ".", f"@app-index search {query.strip()}",
            _SEARCH_TIMEOUT_SECONDS,
        )
        if not result.success:
            return result

        # 解析节点返回的JSON索引结果 → 结构化ToolResult
        try:
            payload = json.loads((result.data or {}).get("output", "{}"))
        except (json.JSONDecodeError, AttributeError):
            return ToolResult(success=False, message=pick_localized(
                "索引结果解析失败",
                "Failed to parse the index result",
                active_language(),
            ), data=result.data)
        if not payload.get("ok"):
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"本机文件检索失败: {payload.get('error', '未知错误')}",
                    f"Local file search failed: {payload.get('error', 'unknown error')}",
                    active_language(),
                ),
            )
        hits = payload.get("hits", [])
        if not hits:
            # S1.3空结果引导(85aba594实证): 附带索引健康度区分"索引空"与"确实无此文件"
            stats = payload.get("index_stats") or {}
            return ToolResult(
                success=True,
                message=_build_no_hit_guidance(query, stats),
                data={"total": 0, "hits": [], "index_stats": stats},
            )
        language = active_language()
        lines = [pick_localized(
            f"本机命中{len(hits)}个文件(按相关度排序):",
            f"{len(hits)} local files matched (sorted by relevance):",
            language,
        )]
        for i, hit in enumerate(hits, start=1):
            lines.append(
                f"{i}. {hit['path']} ({hit['size']} bytes, {hit['mtime']})"
                if language not in (None, "zh")
                else f"{i}. {hit['path']} ({hit['size']}字节, {hit['mtime']})"
            )
        return ToolResult(
            success=True,
            message="\n".join(lines),
            data={"total": len(hits), "hits": hits},
        )
