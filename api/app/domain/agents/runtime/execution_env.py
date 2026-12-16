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

"""执行环境路由器(E2统一工具协议收口, AF轮)

定位: 双形态(W~AE十轮沉淀)的执行面语义**单点收敛**——
1. 会话执行面快照(ExecutionEnvSnapshot): 节点在线/目标环境/授权目录一处建模;
2. 提示词构建(build_env_hint_blocks): E1三分支(prefer_local在线强化/默认在线
   引导/prefer_local离线降级)纯函数化——从planner_react内联文案等价迁移,
   三层防线(主方案§6.4.1)与内建通道(@main-app/@app-fs)判据单点维护。
   (prefer_local的DB查询解析留驻agent_service——属装配细节, 不入纯领域模块)
   3.检索路由引导(AQ): 用户指明文件位置(如"桌面上")时以该位置为第一
   检索目标, 勿先检索无关授权目录空耗轮次(会话21e5e414实证)。
   4.桌面来源离线分支(BJ): 会话来自桌面客户端但连接器离线时注入降级提示——
   防执行者以云端沙箱Linux虚拟桌面"等效替代"用户本机操作(会话817c14be实证:
   空耗40+工具调用在容器内放歌, 用户无法感知)。

回归红线: 既有文案与迁移前逐字等价(planner_react仅为调用方),
既有 test_execution_env_router.py 断言全部保持(web离线零注入红线不变)。
"""
from dataclasses import dataclass
from typing import Optional

from app.domain.agents.language import pick_localized


@dataclass
class ExecutionEnvSnapshot:
    """会话执行面快照(单会话装配时构建一次)

    node_online以工具是否装配为准(local_shell工具注入即在线——与迁移前
    `self._local_shell_tool is not None`判定等价); 在线但目录未上报时
    dirs_hint为None(合法, 不等于离线)。
    """
    prefer_local: bool = False
    node_online: bool = False
    dirs_hint: Optional[str] = None          # 授权目录清单文本(C2)
    client_origin: str = "web"                # 会话客户端来源(AP: 交付方式路由)

    @classmethod
    def from_local_tool(
            cls, local_shell_tool, prefer_local: bool, client_origin: str = "web",
    ) -> "ExecutionEnvSnapshot":
        """按已装配的本地工具构建快照(None即节点离线)

        client_origin: 工具离线(None)时的会话来源兜底入参——桌面来源离线
        分支(BJ)依赖此值; 在线时以工具装配侧标记为准, 非法/缺失值严格兜底web。

        Args:
            local_shell_tool: 本地 Shell 工具
            prefer_local: 是否优先本地
            client_origin: 客户端来源
        """
        if local_shell_tool is None:
            return cls(
                prefer_local=prefer_local, node_online=False,
                client_origin="desktop" if client_origin == "desktop" else "web",
            )
        return cls(
            prefer_local=prefer_local,
            node_online=True,
            dirs_hint=local_shell_tool.get_dirs_hint(),
            # AP: 来源随工具装配传入(装配侧UA识别), 非法/缺失值严格兜底web
            client_origin=(
                "desktop"
                if getattr(local_shell_tool, "client_origin", None) == "desktop"
                else "web"
            ),
        )


def _build_delivery_rule(client_origin: str, language: str | None = None) -> str:
    """AP交付方式按会话来源分流: 桌面=本地打开/预览(原模式, 不经OSS),
    web=local_upload_file上传OSS会话附件; 两来源同持反即兴护栏(AO)。

    web文案与AO轮逐字等价(回归红线); 桌面文案与local_open_file工具语义对齐。

    Args:
        client_origin: 会话客户端来源
        language: 工作语言(文案按此渲染;None=中文)
    """
    if client_origin == "desktop":
        return pick_localized(
            "用户要求打开/查看/交付本机文件时用local_open_file以系统默认程序"
            "打开(文件在用户桌面直接展示), 文本类文件可配合local_read_file"
            "在会话中预览内容, 并告知用户文件路径——"
            "桌面客户端会话的文件交付不经过OSS上传; "
            "严禁为传输文件自建网络通道(本机开端口/HTTP服务/第三方中转)"
            "——有安全风险且不可靠。",
            "When the user wants to open/view/deliver a local file, use local_open_file to "
            "open it with the system default application (the file is shown directly on the "
            "user's desktop); for text files, use local_read_file to preview the content in the "
            "conversation and tell the user the file path. Desktop-client sessions do NOT upload "
            "files to OSS. Never build ad-hoc network channels to transfer files (opening local "
            "ports / running HTTP services / third-party relays) — insecure and unreliable.",
            language,
        )
    return pick_localized(
        "用户要求把本机文件交付(发给我/传上来)时用local_upload_file"
        "上传为会话附件, 用户可直接下载; "
        "严禁为传输文件自建网络通道(本机开端口/HTTP服务/第三方中转)"
        "——有安全风险且不可靠。",
        "When the user asks to deliver a local file (send it to me / upload it), use "
        "local_upload_file to upload it as a session attachment so the user can download it "
        "directly. Never build ad-hoc network channels to transfer files (opening local ports / "
        "running HTTP services / third-party relays) — insecure and unreliable.",
        language,
    )


def build_env_hint_blocks(
        snapshot: ExecutionEnvSnapshot, language: str | None = None,
) -> str:
    """执行面动态提示块(E1一致性, 会话内仅注入一次, 由调用方保证)

    四分支:
    - 节点在线+prefer_local: 强化本机路由(本机路径/文件/应用一律local_*)
    - 节点在线+默认: 引导性判据(本机意图→local_*, 通用任务→云端沙箱)
    - 节点离线+prefer_local: 降级说明(防云端盲找本机路径空耗轮次)
    - 节点离线+桌面来源(BJ): 桌面客户端会话连接器离线说明(防云端虚拟桌面
      替代用户本机操作——云端桌面的画面/声音用户均无法感知)
    节点离线+web来源: 零注入(回归红线, 返回空串)。

    Args:
        snapshot: 快照数据
        language: 工作语言(提示文案按此渲染;None=中文)
    """
    dirs_block = f"\n{snapshot.dirs_hint}" if snapshot.dirs_hint else ""
    delivery_rule = _build_delivery_rule(snapshot.client_origin, language)
    if snapshot.node_online:
        if snapshot.prefer_local:
            return pick_localized(
                "\n\n[执行面更新]\n"
                "用户本机桌面执行面已接入, 且本任务目标环境为用户本机: "
                "文件读写/命令执行/本机应用操作一律优先local_shell_execute与"
                "local_file_search(仅限用户授权目录内, 安全审批在用户侧),"
                "云端沙箱仅用于与本机任务无依赖的辅助步骤(如资料检索);"
                "任务指令中的本机路径(如D:\\Downloads)均指用户本机文件系统;"
                f"{delivery_rule}"
                f"{dirs_block}\n"
                "本机文件检索优先local_file_search(索引覆盖上述授权目录); "
                "未命中时按其返回的索引健康度建议处理, 不做全盘遍历。"
                "用户指明文件所在位置(如'桌面上的'/'下载目录里的'/'D:\\xx\\')时, "
                "以该位置为第一检索目标: 位置在授权目录内用local_file_search/"
                "local_list_dir; 不在授权目录内则直接用local_shell_execute"
                "限定该位置检索(桌面/下载等系统目录可先解析其实际路径), "
                "勿先检索其他授权目录空耗轮次。",
                "\n\n[Execution environment update]\n"
                "The user's local desktop execution environment is connected and is the target "
                "for this task: file read/write, command execution, and local app operations "
                "MUST prefer local_shell_execute and local_file_search (authorized directories "
                "only; approval happens on the user side). The cloud sandbox is only for "
                "auxiliary steps unrelated to local resources (e.g. research). Local paths in the "
                "task (e.g. D:\\Downloads) refer to the user's machine; "
                f"{delivery_rule}"
                f"{dirs_block}\n"
                "Prefer local_file_search for local file lookup (its index covers the authorized "
                "directories above); when it misses, follow its index-health advice and never scan "
                "the whole disk. When the user names a location (e.g. 'on the desktop', 'in the "
                "Downloads folder', 'D:\\xx\\'), search there first: use local_file_search / "
                "local_list_dir if inside authorized directories, otherwise use "
                "local_shell_execute limited to that location (resolve the real path of system "
                "folders first). Do not waste rounds searching other authorized directories first.",
                language,
            )
        return pick_localized(
            "\n\n[执行面更新]\n"
            "用户本机桌面执行面已接入: 可用local_shell_execute在用户本机执行命令"
            "(仅限用户授权目录内, 安全审批在用户侧)。涉及用户本机文件/已安装软件/"
            "打印机等本地资源的任务, 优先规划使用该工具; 通用任务仍使用云端沙箱shell_execute。"
            "路由判据: 用户提到找/打开/处理其电脑(桌面/下载/微信/文档目录等)中的文件, "
            "或引用Windows盘符路径(如D:\\)时, 一律local_file_search/local_shell_execute——"
            "云端沙箱(/home/ubuntu)与用户本机文件系统完全隔离, 在沙箱内检索用户本机文件必然失败; "
            "用户要求打开本机应用(飞书/微信/浏览器等)时用local_open_app(白名单启动器, 一次调用零审批); "
            "读写用户本机文件优先local_read_file/local_write_file/local_list_dir(结构化零注入, "
            "list/read零审批), 复杂处理才用local_shell_execute; "
            f"{delivery_rule}"
            f"{dirs_block}\n"
            "本机文件检索优先local_file_search(索引覆盖上述授权目录); "
            "未命中时按其返回的索引健康度建议处理, 不做全盘遍历。"
            "用户指明文件所在位置(如'桌面上的'/'下载目录里的'/'D:\\xx\\')时, "
            "以该位置为第一检索目标: 位置在授权目录内用local_file_search/"
            "local_list_dir; 不在授权目录内则直接用local_shell_execute"
            "限定该位置检索(桌面/下载等系统目录可先解析其实际路径), "
            "勿先检索其他授权目录空耗轮次。",
            "\n\n[Execution environment update]\n"
            "The user's local desktop execution environment is connected: local_shell_execute can "
            "run commands on the user's machine (authorized directories only; approval happens on "
            "the user side). For tasks involving local files, installed apps, or printers, prefer "
            "these local tools; general tasks still use the cloud sandbox shell_execute. Routing "
            "rule: when the user mentions finding/opening/processing files on their computer "
            "(desktop/downloads/WeChat/documents, etc.) or references a Windows drive path (e.g. "
            "D:\\), always use local_file_search/local_shell_execute — the cloud sandbox "
            "(/home/ubuntu) is fully isolated from the user's filesystem, so searching there will "
            "always fail. To open local apps (Feishu/WeChat/browser, etc.) use local_open_app "
            "(whitelist launcher, one call, no approval). Prefer local_read_file/local_write_file/"
            "local_list_dir for local file I/O (structured, no injection; list/read need no "
            "approval); use local_shell_execute only for complex processing; "
            f"{delivery_rule}"
            f"{dirs_block}\n"
            "Prefer local_file_search for local file lookup (its index covers the authorized "
            "directories above); when it misses, follow its index-health advice and never scan "
            "the whole disk. When the user names a location (e.g. 'on the desktop', 'in the "
            "Downloads folder', 'D:\\xx\\'), search there first: use local_file_search / "
            "local_list_dir if inside authorized directories, otherwise use "
            "local_shell_execute limited to that location (resolve the real path of system "
            "folders first). Do not waste rounds searching other authorized directories first.",
            language,
        )
    if snapshot.prefer_local:
        # 本机任务但节点离线(executor前置校验后的时序窗口/重试重建场景)
        return pick_localized(
            "\n\n[执行面更新]\n"
            "本任务目标环境为用户本机, 但当前用户本机节点离线或未授权: "
            "本次将以云端沙箱降级执行, 涉及用户本机文件/应用的步骤无法完成;"
            "请在结果中向用户说明本机执行面不可用, 建议其打开桌面连接器后重试。",
            "\n\n[Execution environment update]\n"
            "This task targets the user's local machine, but the local node is offline or not "
            "authorized. It will run degraded in the cloud sandbox, and steps involving local "
            "files/apps cannot be completed. Explain in the result that the local execution "
            "environment is unavailable and suggest retrying after opening the desktop connector.",
            language,
        )
    if snapshot.client_origin == "desktop":
        # BJ: 桌面客户端会话但连接器离线——本会话用户在桌面端, 其本机任务
        # 无执行面; 严禁以云端沙箱桌面"等效替代"(云端画面/声音用户无法感知)
        return pick_localized(
            "\n\n[执行面更新]\n"
            "本会话来自用户的桌面客户端, 但其桌面连接器(本机执行面)当前离线: "
            "打开/操作用户本机应用(如音乐/聊天/办公软件)、读写其本机文件等"
            "本机任务本次无法执行。严禁将云端沙箱当作用户本机的替身——"
            "云端Linux桌面(Xvfb/VNC/沙箱浏览器)是另一台机器, 其画面与声音"
            "用户完全无法感知, 在其中操作网页版应用冒充完成本机任务属无效交付;"
            "应向用户说明需在桌面客户端打开连接器后重试, 云端沙箱仅承担"
            "对用户有实际价值的辅助步骤(如资料检索/文档处理)。",
            "\n\n[Execution environment update]\n"
            "This session comes from the user's desktop client, but its desktop connector (local "
            "execution environment) is offline. Tasks that open/operate local apps (music/chat/"
            "office software) or read/write local files cannot run this time. Never treat the "
            "cloud sandbox as a stand-in for the user's machine — the cloud Linux desktop "
            "(Xvfb/VNC/sandbox browser) is a different machine whose screen and audio the user "
            "cannot perceive; operating web apps there and claiming the local task is done is an "
            "invalid delivery. Explain that the user must open the connector in the desktop client "
            "and retry; the cloud sandbox may only handle auxiliary steps that benefit the user "
            "(e.g. research/document processing).",
            language,
        )
    return ""  # 节点离线且web来源: 零注入(回归红线)