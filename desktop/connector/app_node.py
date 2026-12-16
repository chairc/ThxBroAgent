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
本地节点连接器(桌面端sidecar, 轨道二v3-P1最小切片+P2桌面MVP)

职责(对标Manus My Computer"本地双手"): 经出站WSS连接云端api, 接收
Agent下发的命令, 在用户本机受控执行并回传结果。全部安全防线在本侧:
1.授权目录白名单(--dirs): 命令工作目录必须位于授权目录内, 否则拒绝;
2.命令审批: 三模式(auto自动放行/confirm逐条审批默认/readonly只读拒绝)
  + 只读命令白名单免审批(S1.2) + Always-Allow程序名规则(跨会话持久化)
  /会话级精确命令白名单(powershell等包裹形态兜底);
3.高危命令拦截: 内置最小黑名单(格式化/递归强删/关机等), 命中直接拒绝。

双运行形态:
- 控制台模式(默认): 人类直接操作, y/n审批;
- 控制协议模式(--control): Electron壳(桌面MVP)拉起, JSON-lines通信——
  stdout事件流(status/pending_command/command_result) + stdin决策流
  (approve/set_mode/shutdown)。

用法:
  app_node.exe --server http://<api-host>:8000 --token <JWT> \
      --dirs "D:\\work,E:\\data" [--node-id my-pc] [--auto-approve] [--control]

打包(PyInstaller onefile; api venv基于conda Python, 其OpenSSL DLL须显式打包,
否则冻结环境 import ssl 失败——已实测, 勿省略 --add-binary):
  python -m PyInstaller --onefile --name app_node app_node.py \
      --add-binary "<conda根>/Library/bin/libcrypto-3-x64.dll;." \
      --add-binary "<conda根>/Library/bin/libssl-3-x64.dll;."
"""
import argparse
import asyncio
import hashlib
import json
import locale
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import uuid

import websockets

from app_index import handle_index_op

# 内建索引操作前缀(P3索引域): "@app-index build|search <q>|status"
# 只读内建能力(无shell注入面)不经命令审批, 先于安全三检路由
_INDEX_CMD_PREFIX = "@app-index"

# 受限应用启动器前缀(C2/open_app, AC轮): "@main-app open <alias>"
# 白名单别名→实际程序(注册表App Paths/which双解析)→startfile, 不经通用
# shell拼接(零注入面); 合法别名免审批(readonly一票否决仍在前), 3f03c4fd
# 实证: "打开飞书"裸shell路径5次工具调用+125s审批摩擦
_APP_CMD_PREFIX = "@main-app"
# 应用别名表: alias -> (exe名, 中文名)
_APP_ALIASES = {
    "feishu": ("Feishu.exe", "飞书"),
    "lark": ("Feishu.exe", "飞书(Lark)"),
    "wechat": ("WeChat.exe", "微信"),
    "wxwork": ("WXWork.exe", "企业微信"),
    "dingtalk": ("DingTalk.exe", "钉钉"),
    "qq": ("QQ.exe", "QQ"),
    "qqmusic": ("QQMusic.exe", "QQ音乐"),
    "chrome": ("chrome.exe", "Chrome浏览器"),
    "edge": ("msedge.exe", "Edge浏览器"),
    "explorer": ("explorer.exe", "资源管理器"),
    "notepad": ("notepad.exe", "记事本"),
    "calc": ("calc.exe", "计算器"),
}


def resolve_app_path(exe: str):
    """解析应用实际路径: 注册表App Paths(HKLM/HKCU)→which双通道, 未找到返回None"""
    if os.name == "nt":
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(
                        root,
                        r"Software\Microsoft\Windows\CurrentVersion\App Paths"
                        + "\\" + exe,
                    ) as key:
                        path, _ = winreg.QueryValueEx(key, "")
                        if path and os.path.exists(path):
                            return path
                except OSError:
                    continue
        except ImportError:
            pass
    return shutil.which(exe)


def handle_app_op(args: list) -> str:
    """@main-app内建操作(AC): open <alias>——白名单受限启动器"""
    if len(args) < 2 or args[0] != "open":
        return f"用法: {_APP_CMD_PREFIX} open <应用别名>"
    alias = args[1].lower()
    entry = _APP_ALIASES.get(alias)
    if not entry:
        known = ", ".join(sorted(_APP_ALIASES))
        return f"未知应用别名[{alias}]。受支持别名: {known}"
    exe, label = entry
    path = resolve_app_path(exe)
    if not path:
        return f"未在本机找到[{label}](未安装或不在标准路径)。请确认已安装后重试。"
    os.startfile(path)  # 关联启动(detached), 零shell注入面
    return f"已在用户本机启动[{label}]({exe})。"


# 本地文件系统工具组前缀(E2-min/C2收尾, AD轮): "@app-fs list|read|write"
# 内建路由(不经shell, 路径防逃逸): list/read只读免审批, write走正常审批
_FS_CMD_PREFIX = "@app-fs"
_FS_READ_LIMIT_BYTES = 32 * 1024   # read截断(超限提示用shell处理大文件)
_FS_LIST_LIMIT_ENTRIES = 200       # list条目上限
_FS_WRITE_LIMIT_BYTES = 512 * 1024  # write解码后上限
# AN(47301163实证): 本机文件→会话附件交付原语——base64单帧回传,
# 上限须容纳于WS result帧(8MB)与base64膨胀(4/3), 取6MB原文件
_FS_UPLOAD_LIMIT_BYTES = 6 * 1024 * 1024


def _ensure_fs_path_in_dirs(path: str, dirs: list) -> str:
    """校验文件/目录路径位于授权目录内(防逃逸), 返回规范化路径"""
    resolved = os.path.abspath(path)
    for root in dirs:
        root_abs = os.path.abspath(root)
        if resolved == root_abs or resolved.startswith(root_abs + os.sep):
            return resolved
    raise PermissionError(f"路径[{path}]不在授权范围内")


def handle_fs_op(args: list, scope_dirs: list) -> str:
    """@app-fs内建操作(AD/AN): list <dir> / read <path> / write <path> <b64> / upload <path>"""
    import base64
    import datetime

    if len(args) < 2:
        return f"用法: {_FS_CMD_PREFIX} list <目录> | read <文件> | write <文件> <base64内容> | upload <文件>"
    op, target = args[0], args[1]
    try:
        resolved = _ensure_fs_path_in_dirs(target, scope_dirs)
    except PermissionError as e:
        return f"拒绝: {e}"
    if op == "list":
        if not os.path.isdir(resolved):
            return f"目录不存在: {resolved}"
        entries = []
        for name in sorted(os.listdir(resolved))[:_FS_LIST_LIMIT_ENTRIES]:
            full = os.path.join(resolved, name)
            st = os.stat(full)
            entries.append({
                "name": name, "is_dir": os.path.isdir(full),
                "size": st.st_size,
                "mtime": datetime.datetime.fromtimestamp(
                    st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
        return json.dumps({
            "dir": resolved, "total": len(entries), "entries": entries,
        }, ensure_ascii=False)
    if op == "read":
        if not os.path.isfile(resolved):
            return f"文件不存在: {resolved}"
        if os.path.getsize(resolved) > _FS_READ_LIMIT_BYTES:
            return f"文件超过{_FS_READ_LIMIT_BYTES // 1024}KB, 请改用local_shell_execute按需分段读取"
        raw = open(resolved, "rb").read()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return "文件非UTF-8文本(疑似二进制), 请改用local_shell_execute按需处理"
    if op == "write":
        if len(args) < 3:
            return f"用法: {_FS_CMD_PREFIX} write <文件> <base64内容>"
        try:
            content = base64.b64decode(args[2], validate=True)
        except Exception:
            return "内容base64解码失败"
        if len(content) > _FS_WRITE_LIMIT_BYTES:
            return f"内容超过{_FS_WRITE_LIMIT_BYTES // 1024}KB上限"
        parent = os.path.dirname(resolved)
        if not os.path.isdir(parent):
            return f"父目录不存在(不自动创建, 防逃逸): {parent}"
        open(resolved, "wb").write(content)
        return f"已写入[{resolved}]({len(content)}字节)"
    if op == "upload":
        # AN: 本机文件交付原语——base64单帧回传(云端组装为会话附件), 只读免审批
        if not os.path.isfile(resolved):
            return f"文件不存在: {resolved}"
        if os.path.getsize(resolved) > _FS_UPLOAD_LIMIT_BYTES:
            return (f"文件超过{_FS_UPLOAD_LIMIT_BYTES // (1024 * 1024)}MB交付上限, "
                    f"请向用户说明该文件过大无法经会话交付(可改用本机直接操作)")
        raw = open(resolved, "rb").read()
        return json.dumps({
            "path": resolved, "name": os.path.basename(resolved),
            "size": len(raw), "b64": base64.b64encode(raw).decode("ascii"),
        }, ensure_ascii=False)
    return f"未知操作[{op}]: 支持 list/read/write/upload"

# PyInstaller冻结环境下stdout为全缓冲(管道/后台运行时print不可见),
# 按行刷新保证连接/审批/命令日志实时输出, 便于现场排障。
# AK(0.3.18面板实证): 管道默认编码随系统locale(中文Windows=GBK), emit的
# JSON含GBK不可编码字符(如\ufffd)即UnicodeEncodeError→启动即崩exit(1)。
# 显式收敛UTF-8(壳侧chunk.toString('utf-8')无损对齐)+errors=replace
# (代理区字符兜底替换不崩溃), 协议通道永不因编码问题终止
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(line_buffering=True, encoding="utf-8", errors="replace")
    except Exception:
        pass

# 高危命令黑名单(最小集, v3 RiskEngine三级判定后续接管)
_DANGEROUS_PATTERNS = [
    r"rm\s+-rf\s+/(?:\s|$)",          # Linux 递归删根
    r"mkfs\.\w+",                       # 格式化
    r"dd\s+if=.*of=/dev/[sh]d",         # 裸写磁盘
    r"format\s+[a-z]:",                 # Windows 格式化
    r"del\s+/(f|/s).*[cC]:\\",          # Windows 递归强删系统盘
    r"rd\s+/s\s+/q\s+[cC]:\\",          # 同上
    r"shutdown|reboot\s+-f",            # 关机/强制重启
    r"reg\s+(delete|add).*(HKLM|CurrentControlSet)",  # 注册系统级篡改
    r"Remove-Item\s+.*-Recurse\s+-Force\s+\\?C:\\",   # PowerShell 强删系统盘
]
_DANGEROUS_RE = [re.compile(p, re.IGNORECASE) for p in _DANGEROUS_PATTERNS]

# 审批超时: S2人不在场可容忍(桌面端有系统通知触达, 60s→300s防误拒)
APPROVAL_TIMEOUT_SECONDS = 300

# 只读命令白名单(S1.2, f29f017c实证: tasklist验证类命令被审批拦截产生摩擦):
# 白名单程序 + 单命令形态(无重定向/管道/链式)才免审批, 组合形态一律走原审批(RS1)
_READONLY_CMD_RE = re.compile(
    r"^(?:dir|ls|type|cat|where|which|tasklist|systeminfo|ver|hostname|whoami|"
    r"findstr|find|tree|cd|pwd|echo|vol|driverquery|ipconfig|ping|"
    r"Get-ChildItem|Get-Content|Get-Command|Get-Process|Get-Item|Get-Date)\b",
    re.IGNORECASE,
)
# 组合形态特征(重定向/管道/链式): 只读程序+这些符号可能有写副作用, 不免审批
_COMPOSITE_OPS_RE = re.compile(r"[|<>;&`]")
# powershell/pwsh -Command "..."包裹形态: 剥壳后按内层脚本判定
_PS_SHELL_RE = re.compile(
    r'^(?:powershell|pwsh)(?:\.exe)?(?:\s+-[A-Za-z]{1,4})*\s+(?:-Command|-c)\s+(.+)$',
    re.IGNORECASE | re.DOTALL,
)


def is_readonly_command(command: str) -> bool:
    """只读命令判定(S1.2): 白名单程序 + 单命令形态 → 免审批

    powershell包裹形态剥壳后判定内层首cmdlet; 含重定向/管道/链式一律不判只读。
    """
    stripped = command.strip()
    if not stripped:
        return False
    ps_matched = _PS_SHELL_RE.match(stripped)
    if ps_matched:
        stripped = ps_matched.group(1).strip().strip('"').strip("'").strip()
    if not stripped or _COMPOSITE_OPS_RE.search(stripped):
        return False
    return bool(_READONLY_CMD_RE.match(stripped))


def decode_subprocess_output(data: bytes) -> str:
    """子进程输出双编码解码(S1.1, 85aba594实证: 写死UTF-8致GBK中文全乱码)

    Windows cmd/PowerShell默认按系统代码页(中文环境GBK/cp936)输出字节:
    UTF-8严格试解失败→GBK优先回退(中文Windows事实标准)→系统locale兜底。
    """
    if not data:
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    fallbacks = ["gbk", locale.getpreferredencoding(False)]
    for encoding in fallbacks:
        if not encoding:
            continue
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


# Always-Allow程序名规则永不接纳的危险程序(RS2双保险: 高危黑名单之外再拦规则入口)
_NEVER_RULE_PROGRAMS = {
    "rm", "del", "rd", "rmdir", "format", "shutdown", "reg", "diskpart",
    "cipher", "mklink", "taskkill", "powershell", "pwsh", "cmd",
}
# 规则持久化路径(节点数据目录, 与索引db同域; 跨会话生效, 面板可管理)
_ALLOW_RULES_PATH = os.path.join(
    os.path.expanduser("~"), ".thxbro", "allow_rules.json",
)


def load_allow_programs() -> list:
    """加载持久化的Always-Allow程序名规则(损坏/缺失返回空, fail-safe)"""
    try:
        with open(_ALLOW_RULES_PATH, "r", encoding="utf-8") as f:
            programs = json.load(f).get("programs", [])
        return [p for p in programs if isinstance(p, str) and p]
    except (OSError, ValueError):
        return []


def save_allow_programs(programs: list) -> None:
    """持久化程序名规则(原子写: 先写临时文件再替换)"""
    os.makedirs(os.path.dirname(_ALLOW_RULES_PATH), exist_ok=True)
    tmp_path = _ALLOW_RULES_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump({"programs": sorted(set(programs))}, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, _ALLOW_RULES_PATH)


def command_program_token(command: str) -> str:
    """提取命令首token(程序名, 小写)作为规则粒度; 空串=不适用程序名规则

    引号包裹路径(含空格)经shlex正确解析; powershell/cmd包裹形态规则粒度
    过宽(任意脚本), 返回空串维持整条精确匹配。
    """
    stripped = command.strip()
    if not stripped:
        return ""
    try:
        token = shlex.split(stripped)[0]
    except (ValueError, IndexError):
        token = stripped.split()[0]
    token = token.strip('"').strip("'").lower()
    if token in _NEVER_RULE_PROGRAMS:
        return ""
    return token


# 审批模式合法值
MODE_AUTO = "auto"          # 自动放行(信任环境, 等价旧--auto-approve)
MODE_CONFIRM = "confirm"    # 逐条审批(默认)
MODE_READONLY = "readonly"  # 只读: 拒绝一切命令执行(仅保持在线可观测)
_VALID_MODES = (MODE_AUTO, MODE_CONFIRM, MODE_READONLY)
# 模式严格度(AA): 会话帧模式只收紧不放宽——面板模式为安全底线, 帧取更严者生效
_MODE_STRICTNESS = {MODE_AUTO: 0, MODE_CONFIRM: 1, MODE_READONLY: 2}


def _terminate_process_tree(proc: subprocess.Popen) -> None:
    """强制击杀进程树(超时命令回收, 生产实证8f21df24)

    shell=True下subprocess超时仅击杀cmd外壳, 孙进程(PowerShell等)残留
    继续运行——残留扫描进程长时间占用节点串行命令通道, 后续命令排队
    连续超时直至熔断。Windows用taskkill /T /F递归击杀; POSIX用进程组信号。
    """
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, timeout=10,
            )
        else:
            import signal
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        proc.kill()  # 兜底: 至少击杀直接子进程


def is_dangerous(command: str) -> bool:
    return any(p.search(command) for p in _DANGEROUS_RE)


def verify_runtime_manifest(python_home: str) -> bool:
    """校验内嵌Python运行时完整性(manifest哈希锁定, 方案§5.5 PM模式最小版)

    python_home旁的manifest.json记录核心文件sha256; 不匹配/缺失返回False,
    调用方降级为系统PATH(运行时不可信时绝不使用)。
    """
    manifest_path = os.path.join(os.path.dirname(python_home.rstrip("\\/")), "manifest.json")
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        for rel_path, expected in (manifest.get("core_files") or {}).items():
            full = os.path.join(python_home, rel_path)
            digest = hashlib.sha256(open(full, "rb").read()).hexdigest()
            if digest != expected:
                return False
        return True
    except (OSError, ValueError):
        return False


def build_subprocess_env(python_home: str) -> dict:
    """构建子进程环境: 内嵌Python目录前置PATH(python/pip命令优先解析到内嵌版)

    Agent照常下发`python script.py`, 执行环境自动收敛到受控运行时
    (版本一致, 摆脱用户机Python有无/版本漂移)。python_home为空时返回
    继承环境(回退系统PATH)。
    """
    env = os.environ.copy()
    if python_home and os.path.exists(os.path.join(python_home, "python.exe")):
        env["PATH"] = python_home + os.pathsep + env.get("PATH", "")
        # 排除宿主Python干扰变量(embeddable经._pth自解析sys.path)
        for var in ("PYTHONHOME", "PYTHONPATH"):
            env.pop(var, None)
    return env


def resolve_exec_dir(exec_dir: str, authorized_dirs: list) -> str:
    """解析并校验工作目录: 必须位于授权目录内(防命令逃出授权范围)

    比较双方均经abspath规范化(Windows下补当前盘符, 防'/x'与'E:\\x'不同域)
    """
    if not exec_dir or exec_dir == ".":
        return os.path.abspath(authorized_dirs[0])
    resolved = os.path.abspath(exec_dir)
    for root in authorized_dirs:
        root_abs = os.path.abspath(root)
        if resolved == root_abs or resolved.startswith(root_abs + os.sep):
            return resolved
    raise PermissionError(f"目录[{exec_dir}]不在授权范围内: {authorized_dirs}")


class ControlProtocol:
    """JSON-lines控制协议(P2桌面MVP): Electron壳↔sidecar的标准通道

    stdout事件流(每行一个JSON对象):
      {"type":"status","state":"online|offline","node_id":...,"server":...}
      {"type":"pending_command","cmd_id":...,"command":...,"exec_dir":...,"timeout":...}
      {"type":"command_result","cmd_id":...,"status":"ok|denied|timeout|error","exit_code":...}
      {"type":"rules","programs":[...]}                          # Always-Allow规则(S1.2)
      {"type":"status","state":"dirs_updated","dirs":[...],"index_stats":{...}}  # S3
    stdin决策流(每行一个JSON对象):
      {"type":"approve","cmd_id":...,"decision":"allow|always|deny"}
      {"type":"set_mode","mode":"auto|confirm|readonly"}
      {"type":"set_token","token":"<新JWT>"}   # 壳刷新令牌后推送,重连生效
      {"type":"set_dirs","dirs":["D:\\work",...]}  # S3热更新授权目录(免重启)
    WSS命令帧可带会话级作用域(W2, 缺省=节点默认行为):
      {"cmd_id":...,"command":...,"mode":"auto|confirm|readonly",  # 仅本条命令审批判定
       "dirs":"D:\\work,D:\\docs"}  # 与授权目录取交集(只收紧), 空交集拒绝
      {"type":"list_rules"} / {"type":"remove_rule","program":"python"}
      {"type":"shutdown"}
    """

    def __init__(self, mode: str = MODE_CONFIRM, dirs: list = None):
        self.mode = mode if mode in _VALID_MODES else MODE_CONFIRM
        self.token = ""  # 当前有效token(壳可经set_token热更新, 重连握手使用)
        self.dirs = [os.path.abspath(d) for d in (dirs or [])]  # 授权目录(S3可热更新)
        self.ws = None  # 当前WSS连接(S3: run()注入; set_dirs/set_mode经此上行热更新)
        self._loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()
        self._pending: dict = {}  # cmd_id -> Future["allow"|"deny"]
        self._always_allowed: set = set()  # 会话级精确命令白名单(程序名规则不适用时兜底)
        # Always-Allow程序名规则(跨会话持久化, S1.2): 首次"总是允许"即信任该程序
        self._allow_programs: set = set(load_allow_programs())

    def emit(self, event: dict) -> None:
        """向壳输出事件(单行JSON, 行缓冲实时可见)

        AK: 管道断裂等IO异常吞并防崩——壳消亡时静默, 断线重连与
        shutdown协议兜底(审批等待方有300s超时deny的fail-safe)。
        """
        try:
            print(json.dumps(event, ensure_ascii=False), flush=True)
        except Exception:
            pass

    async def _ws_uplink(self, payload: str) -> None:
        """WSS上行热更新(dirs_changed/mode_changed), 失败即断连自愈

        原_ws_send_safe静默吞异常+依赖"断线重连兜底"——连接假死(TCP未断但
        send失败)时上行永久丢失且永不重连, 云端在线表目录陈旧(2026-10-24
        授权目录不回显实证: 节点心跳在线但authorized_dirs停留spawn时快照)。
        现send失败主动close当前连接: run()重连后的注册帧携带最新
        protocol.dirs/mode, 云端元数据必然收敛(整环<2s, 远小于UI 60s观察窗)。
        """
        ws = self.ws
        if ws is None:
            return  # 离线窗口: 重连注册帧会同步最新dirs/mode, 无需补发
        try:
            await ws.send(payload)
        except Exception:
            self.emit({"type": "status", "state": "ws_uplink_failed",
                       "error": "上行失败, 断开重连以同步云端元数据"})
            try:
                await ws.close()
            except Exception:
                pass  # close失败也无碍: 连接已假死, 心跳超时自然断开重连

    async def request_approval(self, cmd: dict) -> str:
        """审批入口: 模式门控→白名单→上报待决→等待决策

        Returns:
            "allow"/"deny"(always决策在内部消化进白名单后放行)
        """
        command = str(cmd.get("command", ""))
        cmd_id = str(cmd.get("cmd_id", ""))
        # 会话级模式裁决(AA修订): 帧mode仅收紧不放宽——面板模式为节点安全底线,
        # 帧与其取更严者生效(面板confirm时会话auto不可绕过审批; 面板auto时
        # 会话confirm/readonly正常收紧); 缺省用节点面板模式
        frame_mode = str(cmd.get("mode", ""))
        if frame_mode in _VALID_MODES:
            effective_mode = max(
                (frame_mode, self.mode), key=lambda m: _MODE_STRICTNESS[m],
            )
            if _MODE_STRICTNESS[frame_mode] < _MODE_STRICTNESS[effective_mode]:
                self.emit({
                    "type": "status", "state": "mode_tightened",
                    "frame_mode": frame_mode, "effective_mode": effective_mode,
                    "detail": f"会话请求[{frame_mode}]宽于面板设置, 已按[{effective_mode}]执行",
                })
        else:
            effective_mode = self.mode
        if effective_mode == MODE_READONLY:
            return "deny"
        # 受限启动器免审批(AC): 合法别名的@main-app命令放行(白名单映射+
        # startfile零注入面, readonly已在上方一票否决); 非法别名不在此放行
        # (execute_command内建路由返回用法提示, 不产生副作用)
        if command.strip().startswith(_APP_CMD_PREFIX):
            tokens = command.strip().split()
            if (len(tokens) >= 3 and tokens[1] == "open"
                    and tokens[2].lower() in _APP_ALIASES):
                return "allow"
        # 只读fs操作免审批(AD/AN): list/read/upload无副作用, 随S1只读白名单语义放行;
        # write不匹配此分支→走正常审批(confirm弹窗/auto放行/readonly已拒)
        if command.strip().startswith(_FS_CMD_PREFIX):
            head = command.strip().split(maxsplit=2)
            if len(head) >= 2 and head[1] in ("list", "read", "upload"):
                return "allow"
        # 免审批三通道(S1.2): auto模式 / 只读命令 / 程序名规则或整条精确匹配
        if (effective_mode == MODE_AUTO or is_readonly_command(command)
                or command_program_token(command) in self._allow_programs
                or command in self._always_allowed):
            return "allow"

        future: asyncio.Future = self._loop.create_future()
        self._pending[cmd_id] = future
        self.emit({
            "type": "pending_command", "cmd_id": cmd_id, "command": command,
            "exec_dir": str(cmd.get("exec_dir", ".")),
            "timeout": str(cmd.get("timeout", 300)),
        })
        try:
            decision = await asyncio.wait_for(future, timeout=APPROVAL_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            decision = "deny"  # 审批超时视为拒绝(fail-closed)
        finally:
            self._pending.pop(cmd_id, None)

        if decision == "always":
            # 程序名规则优先(Manus "trusted task"语义, 跨会话持久化);
            # powershell等包裹形态token为空, 回落整条精确匹配(防任意脚本放大)
            program = command_program_token(command)
            if program:
                self._allow_programs.add(program)
                save_allow_programs(self._allow_programs)
            else:
                self._always_allowed.add(command)
            return "allow"
        return "allow" if decision == "allow" else "deny"

    def handle_line(self, line: str) -> None:
        """处理stdin决策行(reader线程调用, 经call_soon_threadsafe入事件循环)"""
        try:
            msg = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            return  # 噪音行忽略(协议容错)
        msg_type = msg.get("type")
        if msg_type == "approve":
            future = self._pending.get(str(msg.get("cmd_id", "")))
            if future is not None and not future.done():
                self._loop.call_soon_threadsafe(
                    future.set_result, str(msg.get("decision", "deny")),
                )
        elif msg_type == "set_mode":
            mode = str(msg.get("mode", ""))
            if mode in _VALID_MODES:
                self.mode = mode
                self.emit({"type": "status", "state": "mode_changed", "mode": mode})
                # AA: 模式热更新上行刷新云端meta(会话UI禁用范围即时同步,
                # 与set_dirs同款线程安全上行; 失败断连自愈见_ws_uplink)
                if self.ws is not None:
                    payload = json.dumps(
                        {"type": "mode_changed", "approval_mode": mode},
                    )
                    self._loop.call_soon_threadsafe(
                        lambda p=payload: self._loop.create_task(self._ws_uplink(p)),
                    )
        elif msg_type == "set_token":
            token = str(msg.get("token", ""))
            if token:
                self.token = token  # 热更新: 当前连接保持(令牌仅握手校验),断线重连用新值
                self.emit({"type": "status", "state": "token_updated"})
        elif msg_type == "set_dirs":
            # S3目录热更新: 热替换授权目录集合(新命令立即生效, 不中断在途命令);
            # 空目录集拒绝(至少保留一个, 防"裸奔"); 同时上行dirs_changed刷新云端元数据
            dirs = [str(d).strip() for d in (msg.get("dirs") or []) if str(d).strip()]
            if dirs:
                self.dirs = [os.path.abspath(d) for d in dirs]
                stats = json.loads(handle_index_op(["status"], self.dirs))
                self.emit({
                    "type": "status", "state": "dirs_updated", "dirs": self.dirs,
                    "index_stats": {"files": stats.get("files", 0),
                                    "built_at": stats.get("built_at")},
                })
                if self.ws is not None:
                    payload = json.dumps(
                        {"type": "dirs_changed", "authorized_dirs": ";".join(self.dirs)},
                        ensure_ascii=False,
                    )
                    self._loop.call_soon_threadsafe(
                        lambda p=payload: self._loop.create_task(self._ws_uplink(p)),
                    )
        elif msg_type == "list_rules":
            # 查询Always-Allow程序名规则(面板管理入口, S1.2)
            self.emit({
                "type": "rules", "programs": sorted(self._allow_programs),
            })
        elif msg_type == "remove_rule":
            program = str(msg.get("program", "")).lower()
            if program in self._allow_programs:
                self._allow_programs.discard(program)
                save_allow_programs(self._allow_programs)
                self.emit({"type": "status", "state": "rule_removed", "program": program})
        elif msg_type == "shutdown":
            self.emit({"type": "status", "state": "shutdown"})
            os._exit(0)  # 立即退出(reader线程无事件循环上下文)


async def _stdin_reader(protocol: ControlProtocol) -> None:
    """stdin决策行读取(阻塞IO经线程池, EOF即结束)"""
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:  # EOF: 壳已退出, sidecar随之退出
            protocol.emit({"type": "status", "state": "shell_gone"})
            os._exit(0)
        if line.strip():
            protocol.handle_line(line)


async def approve(command: str, exec_dir: str) -> bool:
    """控制台命令审批(60s无响应视为拒绝)"""
    print("\n" + "=" * 60)
    print(f"[待审批命令] 工作目录: {exec_dir}")
    print(f"  {command}")
    print("=" * 60)
    try:
        loop = asyncio.get_running_loop()
        answer_future = loop.run_in_executor(
            None,
            lambda: input("允许执行吗? [y/N] (60秒无响应自动拒绝): ").strip().lower(),
        )
        answer = await asyncio.wait_for(answer_future, timeout=APPROVAL_TIMEOUT_SECONDS)
        return answer in ("y", "yes")
    except (asyncio.TimeoutError, EOFError):
        return False


async def execute_command(
        cmd: dict,
        authorized_dirs: list,
        auto_approve: bool = False,
        approval_fn=None,
        env: dict = None,
) -> dict:
    """执行单条命令: 安全三检(黑名单/目录/审批) → subprocess → 结果字典

    Args:
        approval_fn: 审批回调(cmd->"allow"/"deny"), 控制协议模式注入;
            None时走控制台交互(auto_approve=True则放行)
        env: 子进程环境(None=继承; 内嵌Python运行时经build_subprocess_env前置PATH)
    """
    command = cmd.get("command", "")
    exec_dir = cmd.get("exec_dir", ".")
    timeout = int(cmd.get("timeout", 300))

    # 会话级作用域(W2: 命令帧可带mode/dirs, Web会话侧每次任务选择)
    # mode仅影响本条命令的审批判定(等价面板模式切换, 值域校验);
    # dirs与节点全局授权目录取交集——只能收紧不能放宽, 交集空=越权拒绝
    cmd_dirs = [os.path.abspath(str(d).strip())
                for d in str(cmd.get("dirs", "")).split(",") if str(d).strip()]
    scope_dirs = [d for d in cmd_dirs if d in authorized_dirs] if cmd_dirs else list(authorized_dirs)
    if cmd_dirs and not scope_dirs:
        return {"status": "denied", "exit_code": -1, "output": "",
                "error": "命令工作目录不在节点授权范围内(会话级目录与授权目录无交集)"}

    # 索引内建操作(P3): 只读, 无注入面, 硬约束授权目录, 不走审批
    if command.strip().startswith(_INDEX_CMD_PREFIX):
        args = command.strip().split()[1:]
        output = handle_index_op(args, scope_dirs)
        return {"status": "ok", "exit_code": 0, "output": output, "error": ""}

    try:
        work_dir = resolve_exec_dir(exec_dir, scope_dirs)
    except PermissionError as e:
        return {"status": "denied", "exit_code": -1, "output": "", "error": str(e)}

    if is_dangerous(command):
        return {"status": "denied", "exit_code": -1, "output": "",
                "error": f"命令命中高危黑名单,已拒绝: {command[:120]}"}

    if approval_fn is not None:
        if await approval_fn(cmd) != "allow":
            return {"status": "denied", "exit_code": -1, "output": "",
                    "error": "用户拒绝执行该命令(或模式拦截/审批超时)"}
    elif not auto_approve and not await approve(command, work_dir):
        return {"status": "denied", "exit_code": -1, "output": "",
                "error": "用户拒绝执行该命令(或审批超时)"}

    # 受限应用启动器(AC/open_app): 审批已过(合法别名免审批/readonly一票否决),
    # 白名单别名startfile启动, 免通用shell与目录约束(应用启动无工作目录语义)
    if command.strip().startswith(_APP_CMD_PREFIX):
        args = command.strip().split()[1:]
        output = handle_app_op(args)
        return {"status": "ok", "exit_code": 0, "output": output, "error": ""}

    # 本地文件系统工具组(AD): 审批已过(read/list只读免审批, write走正常审批),
    # 路径防逃逸+配额在内建路由内; shlex分词支持带空格路径(工具层引号包裹)
    if command.strip().startswith(_FS_CMD_PREFIX):
        try:
            args = shlex.split(command.strip())[1:]
        except ValueError as e:
            return {"status": "ok", "exit_code": 0,
                    "output": f"命令分词失败({e}), 路径请用双引号包裹", "error": ""}
        output = handle_fs_op(args, scope_dirs)
        return {"status": "ok", "exit_code": 0, "output": output, "error": ""}

    try:
        # bytes输出+双编码解码(S1.1): Windows子进程默认GBK代码页, 写死UTF-8必乱码
        # Popen+communicate(R2): 超时可击杀整棵进程树(run+shell=True仅杀外壳,
        # 残留孙进程占用串行命令通道, 实证8f21df24)
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=work_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=(os.name != "nt"),  # POSIX进程组(击杀用)
        )
        try:
            stdout_b, stderr_b = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _terminate_process_tree(proc)
            try:
                stdout_b, stderr_b = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout_b, stderr_b = b"", b""
            return {
                "status": "timeout", "exit_code": -1,
                "output": decode_subprocess_output(stdout_b)[-20000:],
                "error": f"命令执行超时({timeout}s), 超时进程已终止",
            }
        return {
            "status": "ok",
            "exit_code": proc.returncode,
            "output": decode_subprocess_output(stdout_b)[-20000:],
            "error": decode_subprocess_output(stderr_b)[-4000:],
        }
    except Exception as e:
        return {"status": "error", "exit_code": -1, "output": "", "error": str(e)}


async def run(server: str, token: str, dirs: str, node_id: str,
              auto_approve: bool, control: bool = False,
              python_home: str = "") -> None:
    """连接器主循环: 断线指数退避重连, 常驻即"24/7本地执行节点"

    python_home: 内嵌Python运行时目录(P3); manifest校验通过则PATH前置
    (python命令收敛到受控运行时), 失败降级系统PATH并上报。
    """
    authorized_dirs = [os.path.abspath(d) for d in dirs.split(",") if d.strip()]
    if not authorized_dirs:
        sys.exit("--dirs 至少指定一个授权目录")
    node_id = node_id or f"{platform.node() or 'pc'}-{uuid.uuid4().hex[:6]}"
    ws_url = server.rstrip("/").replace("http://", "ws://").replace("https://", "wss://") \
        + "/api/connector/ws"

    # 内嵌运行时(P3): manifest哈希校验, 不可信即降级系统PATH(fail-safe)
    runtime_state = "system"
    subprocess_env = None
    if python_home:
        if verify_runtime_manifest(python_home):
            subprocess_env = build_subprocess_env(python_home)
            runtime_state = "embedded"
        else:
            print("[运行时] manifest校验失败, 降级系统PATH", flush=True)

    protocol: ControlProtocol = None
    if control:
        protocol = ControlProtocol(
            mode=MODE_AUTO if auto_approve else MODE_CONFIRM, dirs=authorized_dirs,
        )
        asyncio.get_running_loop().create_task(_stdin_reader(protocol))
    approval_fn = protocol.request_approval if protocol else None

    if not control:
        print("本地节点连接器")
        print(f"  服务器: {server}")
        print(f"  节点ID: {node_id}")
        print(f"  授权目录: {authorized_dirs}")
        print(f"  审批模式: {'自动放行(仅验证用)' if auto_approve else '每命令确认'}")
        print(f"  Python运行时: {runtime_state}")
    else:
        protocol.emit({"type": "status", "state": "starting", "node_id": node_id,
                       "server": server, "dirs": authorized_dirs, "mode": protocol.mode,
                       "python_runtime": runtime_state})

    backoff = 1
    while True:
        try:
            # token优先取壳热更新值(令牌刷新后无需重启sidecar)
            effective_token = (protocol.token if protocol and protocol.token else token)
            # AL(0.3.19面板实证): websockets>=14默认读环境代理变量, 用户机代理
            # 工具(clash类)劫持WSS长连接且对WS帧转发不良→"no close frame"3秒死
            # 循环。内网10.x语义本就该直连, 显式proxy=None免疫代理环境干扰
            async with websockets.connect(
                ws_url, additional_headers={"Authorization": f"Bearer {effective_token}"},
                ping_interval=20, ping_timeout=20, max_size=8 * 1024 * 1024,
                proxy=None,
            ) as ws:
                backoff = 1
                if protocol:
                    protocol.emit({"type": "status", "state": "online", "node_id": node_id})
                    protocol.ws = ws  # S3: set_dirs/set_mode经此上行热更新(失败断连自愈)
                else:
                    print(f"[已连接] {ws_url}")
                # 注册帧目录取协议热更新值(S3: 断线重连不回退到启动时旧目录);
                # approval_mode上报面板当前审批模式(AA: 会话UI按其禁用更宽选项)
                register_dirs = protocol.dirs if protocol else authorized_dirs
                register_mode = (protocol.mode if protocol
                                 else (MODE_AUTO if auto_approve else MODE_CONFIRM))
                await ws.send(json.dumps({
                    "type": "register",
                    "node_id": node_id,
                    "platform": f"{platform.system()}/{platform.machine()}",
                    "hostname": platform.node(),
                    "authorized_dirs": ";".join(register_dirs),
                    "approval_mode": register_mode,
                }, ensure_ascii=False))
                async for raw in ws:
                    msg = json.loads(raw)
                    msg_type = msg.get("type")
                    if msg_type == "notify":
                        # 云端推送(S2): 会话终局通知转发壳弹系统通知(非命令不回结果)
                        if protocol:
                            protocol.emit({
                                "type": "notify", "event": msg.get("event", ""),
                                "title": msg.get("title", ""),
                                "message": msg.get("message", ""),
                            })
                        else:
                            print(f"[通知] {msg.get('title', '')}: {msg.get('message', '')}", flush=True)
                        continue
                    if msg_type == "request_dirs":
                        # AE目录授权请求: 转发面板确认卡(允许后走set_dirs热更新;
                        # 拒绝/超时仅隐藏, 云端侧由前端轮询超时自然收敛)
                        if protocol:
                            protocol.emit({
                                "type": "pending_dirs",
                                "dir": str(msg.get("dir", ""))[:260],
                                "session_id": str(msg.get("session_id", ""))[:64],
                            })
                        else:
                            print(f"[目录授权请求] {msg.get('dir', '')} "
                                  f"(仅控制协议模式支持确认)", flush=True)
                        continue
                    if msg_type != "cmd":
                        continue
                    cmd_id = msg["cmd_id"]
                    if not protocol:
                        print(f"[收到命令] {msg.get('command', '')[:80]}")
                    # S3: 协议模式下取热更新目录(空则回退启动目录, fail-safe)
                    exec_dirs = (protocol.dirs if protocol and protocol.dirs else authorized_dirs)
                    result = await execute_command(
                        msg, exec_dirs, auto_approve,
                        approval_fn=approval_fn, env=subprocess_env,
                    )
                    if protocol:
                        protocol.emit({"type": "command_result", "cmd_id": cmd_id,
                                       "status": result.get("status", ""),
                                       "exit_code": result.get("exit_code", -1)})
                    await ws.send(json.dumps(
                        {"type": "result", "cmd_id": cmd_id, "result": result},
                        ensure_ascii=False,
                    ))
        except Exception as e:
            if protocol:
                protocol.emit({"type": "status", "state": "offline", "error": str(e)[:300]})
            else:
                print(f"[连接断开] {e}, {backoff}秒后重连...")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)
        finally:
            # 连接结束(正常关闭/异常断开)统一清句柄: 防假死连接残留导致
            # 后续上行打到死对象(配合_ws_uplink失败即断连, 重连注册帧自愈)
            if protocol:
                protocol.ws = None


def _force_utf8_stdio() -> None:
    r"""钉死stdin/stdout为UTF-8(cbfaf8d7)

    根因实证: PyInstaller子进程的Python stdio默认按locale(Windows中文=GBK)
    解码管道, 壳(Node)写入的UTF-8中文帧被解码成乱码("D:\文档"→"D:\鏂囨。"),
    set_dirs从未生效。与壳侧frame_codec(\\uXXXX转义)双保险: 本侧显式UTF-8
    后, 即使上游直发UTF-8原文也能正确解码; errors=replace防极端字节炸
    reader(协议层JSON解析容错兜底)。reconfigure失败(非TextIOWrapper环境)
    静默跳过, 壳侧ASCII-safe帧仍可正常工作。
    """
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main() -> None:
    _force_utf8_stdio()  # 须在stdin reader启动前(编码钉死是控制协议正确性前提)
    parser = argparse.ArgumentParser(description="本地节点连接器")
    parser.add_argument("--server", required=True, help="云端api地址, 如 你的IP http://xx.xx.xx.xx:8000")
    parser.add_argument("--token", required=True, help="访问令牌(JWT access token)")
    parser.add_argument("--dirs", required=True, help="授权目录(逗号分隔), 命令仅可在其内执行")
    parser.add_argument("--node-id", default="", help="节点标识(默认 主机名-随机后缀)")
    parser.add_argument("--auto-approve", action="store_true", help="跳过命令审批(仅自动化验证用)")
    parser.add_argument("--control", action="store_true", help="控制协议模式(JSON-lines, Electron壳拉起用)")
    parser.add_argument("--python-home", default="", help="内嵌Python运行时目录(P3, manifest校验失败自动降级系统PATH)")
    args = parser.parse_args()
    asyncio.run(run(args.server, args.token, args.dirs, args.node_id,
                    args.auto_approve, args.control, args.python_home))


if __name__ == "__main__":
    main()
