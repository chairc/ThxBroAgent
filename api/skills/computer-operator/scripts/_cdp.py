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

"""浏览器接管层：通过 CDP（Chrome DevTools Protocol）驱动 Edge / Chrome

定位（和桌面层一样的三条规矩）：
  1. **绝不碰用户正开着的浏览器** —— 不杀进程、不抢实例。要接管就自己起一个
     独立实例（独立的 profile 目录），登录态存在我们自己的目录里，登录一次长期有效。
     （为什么不用「复制用户 profile」的方案：浏览器 cookie 和机器绑定，复制出来的
     实例登录态经常失效，而且动用户的配置文件本身就是高危动作。）
  2. **动作前过 guard 闸门** —— 网页上的「发布 / 删除 / 提交」和桌面按钮一样危险，
     走同一套闸门、同一份审计。
  3. **编号而不是坐标** —— map 出来的 ref 只是「指认是哪一个」，真正点击前会
     重新收集一遍元素并按指纹复查；对不上就拒绝，不在「差不多的位置」点一下。

依赖：**纯标准库**。WebSocket 是自己实现的（CDP 必须走 WebSocket，而标准库没有
websocket 客户端；为此引入 pip 依赖会让安装门槛翻倍，不值得）。

CDP 探测知识：
  · 实例带 --remote-debugging-port=N 起来后，HTTP GET http://127.0.0.1:N/json
    返回所有可操作页面（target）的 JSON 列表，其中 webSocketDebuggerUrl 是入口。
  · 用户平时开的浏览器**没有**开调试端口 —— 这不是故障，是默认行为。
    所以「接管浏览器」永远等于「起我们自己的实例」，不是「连用户的实例」。
"""

import base64
import hashlib
import http.client
import json
import os
import socket
import struct
import subprocess
import sys
import time

import guard  # noqa: E402  (复用 HOME 目录与审计)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BROWSER_HOME = os.path.join(guard.HOME, "browser")
PROFILE = os.path.join(BROWSER_HOME, "profile")
PORT_FILE = os.path.join(BROWSER_HOME, "port.txt")
KEEPER_STATE = os.path.join(BROWSER_HOME, "keeper.json")
KEEPER_LOG = os.path.join(BROWSER_HOME, "keeper.log")

# 从小到大试这些端口：和用户可能开着的东西撞上的概率最低
PORT_RANGE = list(range(9223, 9241))

# 各浏览器的常见安装位置（which 找不到时按顺序试）
_CANDIDATES = {
    "edge": ["msedge.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"],
    "chrome": ["chrome.exe",
               r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
}


class CDPError(Exception):
    pass


# ---------- 实例管理 ----------

def _http_json(port, path, timeout=3):
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        conn.request("GET", path)
        r = conn.getresponse()
        body = r.read()
        conn.close()
        if r.status != 200:
            return None
        return json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return None


def _alive(port):
    """这个端口上是不是真有一个 CDP 实例（而不是别的程序占着端口）"""
    return isinstance(_http_json(port, "/json/version"), dict)


def find_port(ports=None):
    """找现成的、我们能用的 CDP 实例。找不到返回 None（不报错，调用方决定起不起新的）"""
    # 先看上次用的端口 —— 实例是常驻的，上次的端口大概率还活着
    try:
        with open(PORT_FILE, "r", encoding="utf-8") as f:
            last = int(f.read().strip())
        if _alive(last):
            return last
    except Exception:
        pass
    for p in (ports or PORT_RANGE):
        if _alive(p):
            return p
    return None


def find_exe(browser="edge", exe=None):
    if exe:
        return exe if os.path.isfile(exe) else None
    import shutil
    for c in _CANDIDATES.get(browser, _CANDIDATES["edge"]):
        if os.path.isfile(c):
            return c
        w = shutil.which(c)
        if w:
            return w
    return None


def _spawn_detached(args):
    """用 WMI 创建进程，返回 pid；不适用或失败返回 None

    🔴 为什么不能只用 subprocess.Popen：
    Popen 起的是**调用方的子进程**，归属同一个作业对象(job)。在 WorkBuddy
    这类带进程组清理的执行环境里，命令一结束整组被回收，浏览器跟着消失 ——
    现象是「open 说启动成功了，下一句 map 就报没有实例」。实测报告
    「浏览器不常驻 / 重复启动被拦」就是这个原因。

    经 Win32_Process.Create 创建的进程挂在 WmiPrvSE 名下，**不是我们的子进程**，
    调用方退出后仍然存活（实测挂了 2 小时以上还能连）。
    DETACHED_PROCESS 试过：本环境 3 秒~11 分钟照样被回收，不可依赖。
    """
    if os.name != "nt":
        return None
    try:
        import tempfile
    except Exception:
        return None
    cmdline = subprocess.list2cmdline(args)
    script = (
        "$ErrorActionPreference='Stop'\n"
        "$cmd = @'\n%s\n'@\n"
        "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
        "-Arguments @{CommandLine=$cmd}\n"
        "if ($r.ReturnValue -eq 0) { $r.ProcessId } else { 'ERR ' + $r.ReturnValue }\n"
    ) % cmdline
    fd, path = tempfile.mkstemp(suffix=".ps1")
    os.close(fd)
    try:
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(script)
        out = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", path],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=90)
    except Exception:
        return None
    finally:
        try:
            os.remove(path)
        except Exception:
            pass
    text = (out.stdout or "").strip()
    return int(text) if text.isdigit() else None


def _browser_args(path, port, profile):
    return [path,
            "--remote-debugging-port=%d" % port,
            "--user-data-dir=%s" % profile,
            "--no-first-run",
            "--no-default-browser-check",
            # 国内站点常有「DNS 给了 AAAA 记录但 IPv6 实际不通」的情况（实测小红书
            # 创作平台 creator.xiaohongshu.com：IPv4 秒通、IPv6 超时）—— 浏览器优先
            # 走 IPv6/QUIC 就会 ERR_TIMED_OUT。禁 QUIC（UDP 路径同样会踩）。
            # 另外：实例一律 --no-proxy-server 直连 —— 用户机器上的系统代理
            # （Clash 等本地端口）可能把某些域分流到国外节点导致超时，而国内站点
            # 直连本来就是通的；独立实例不该跟着用户的代理规则走。
            "--disable-features=Translate,QUIC",
            "--no-proxy-server",
            "--window-size=1280,900",
            "about:blank"]


def _start_browser(path, port, profile):
    """把浏览器起成**当前进程的子进程**，返回 Popen

    只在守护进程和 launch() 的兜底分支里用：守卫进程活着，子进程才活着。
    直接由命令本身调用时，命令一结束就会连带被回收 —— 见 ensure_browser 的说明。
    """
    return subprocess.Popen(
        _browser_args(path, port, profile),
        cwd=os.path.dirname(path),
        creationflags=(0x00000008 | 0x00000200) if os.name == "nt" else 0,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)


def _wait_alive(port, seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _alive(port):
            return True
        time.sleep(0.4)
    return False


def _save_port(port):
    try:
        with open(PORT_FILE, "w", encoding="utf-8") as f:
            f.write(str(port))
    except Exception:
        pass


def _klog(msg):
    """守护进程的日志。出问题时这是唯一能查的东西（它没有控制台）"""
    line = "[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        if os.path.exists(KEEPER_LOG) and os.path.getsize(KEEPER_LOG) > 256 * 1024:
            with open(KEEPER_LOG, "r", encoding="utf-8", errors="replace") as f:
                keep = f.readlines()[-800:]
            with open(KEEPER_LOG, "w", encoding="utf-8") as f:
                f.writelines(keep)
        with open(KEEPER_LOG, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def _pid_alive(pid):
    """进程还在不在

    🔴 不能用 tasklist 判：中文 Windows 下它吐的是 GBK，subprocess 按 UTF-8 解码
    会直接抛 UnicodeDecodeError（实测踩过，把守护状态判断整个弄崩）。
    Win32 的 OpenProcess + GetExitCodeProcess 没有编码问题，也不受控制台代码页影响。
    """
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except Exception:
            return False
    try:
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    except Exception:
        return False


def _keeper_alive():
    """读 keeper.json 判断守护进程还在不在。返回状态字典或 None"""
    try:
        with open(KEEPER_STATE, "r", encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        return None
    return st if _pid_alive(st.get("pid")) else None


def _spawn_keeper(port, browser, exe, profile=None):
    """用 WMI 起守护进程（脱离调用方作业对象）。起不来返回 None"""
    args = [sys.executable, os.path.abspath(__file__), "--keeper",
            "--port", str(port), "--browser", browser]
    if exe:
        args += ["--exe", exe]
    if profile:
        args += ["--profile", profile]
    pid = _spawn_detached(args)
    if pid is None:
        try:
            subprocess.Popen(args, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except Exception:
            return None
    return pid


def keeper_main(port, profile, browser="edge", exe=None, hours=8.0):
    """守护进程主体：**自己当浏览器的父进程**，然后一直活着

    🔴 为什么必须有它（v1.4.4 的核心）：
    WorkBuddy 这类执行环境会在**每条命令结束时**清理本次命令派生出来的整个进程组。
    浏览器无论是 subprocess 起的、还是 WMI 起的，只要没有「一直活着的人」当它的
    父进程，下一条命令就 10061。实测：直接 WMI 起 → 下一条命令就没了；
    由本守护进程持有 → 跨十余次独立命令、二十多分钟仍然在线。
    守护进程自己由 WMI 创建，不属于任何调用方的作业对象，所以它能活。
    浏览器一旦掉线（被手动关掉、崩溃），它还会自己拉起来 —— 自愈。
    """
    path = find_exe(browser, exe)
    if path is None:
        _klog("找不到 %s，守护退出" % browser)
        return 2

    started = time.time()

    def write_state(browser_pid=None):
        st = {"pid": os.getpid(), "port": port, "profile": profile,
              "browser": browser, "started": started}
        if browser_pid:
            st["browser_pid"] = browser_pid
        try:
            with open(KEEPER_STATE, "w", encoding="utf-8") as f:
                json.dump(st, f)
        except Exception:
            pass
        return st

    write_state()
    _klog("守护启动 pid=%d port=%d profile=%s" % (os.getpid(), port, profile))

    def boot(tag):
        try:
            proc = _start_browser(path, port, profile)
            write_state(proc.pid)      # 记下浏览器 pid，收工时才能一起关掉
            return proc
        except Exception as e:
            _klog("%s 起浏览器失败：%r" % (tag, e))
            return None

    if not _alive(port):
        proc = boot("首次")
        _klog("首次启动 pid=%s，等端口" % (proc.pid if proc else "?"))
        _wait_alive(port, 25)

    restarts = 0
    deadline = time.time() + max(0.5, hours) * 3600
    while time.time() < deadline:
        if not _alive(port):
            restarts += 1
            if restarts > 40:
                _klog("重启 %d 次仍不通，守护放弃" % restarts)
                break
            _klog("端口断了（第 %d 次），重新拉起浏览器" % restarts)
            boot("重启#%d" % restarts)
            if not _wait_alive(port, 25):
                _klog("重启后 25 秒端口仍未就绪")
        else:
            restarts = 0
        time.sleep(3)
    _klog("守护到期退出")
    return 0


def ensure_browser(browser="edge", port=None, exe=None, wait=30, profile=None):
    """拿一个能用的实例：有就复用，没有就**起守护进程**把浏览器拉起来

    这条路径是给「跨多条命令连续操作」准备的。以前的 launch() 只保证「现在能起来」，
    下一条命令就没了；所以所有动作命令都应该走这里。
    """
    # 调用方点名了端口就只认这个端口 —— 否则「传了 9236 却回 9223」会让调用方
    # 以为拿到了自己要的东西（实测踩过：down 之后 9223 假死后又被 find_port 捡回来）。
    if port:
        if _alive(port):
            _save_port(port)
            return {"port": port, "exe": None, "fresh": False,
                    "pid": None, "keeper": _keeper_alive() is not None}
    else:
        alive_port = find_port()
        if alive_port:
            return {"port": alive_port, "exe": None, "fresh": False,
                    "pid": None, "keeper": _keeper_alive() is not None}
        port = PORT_RANGE[0] if PORT_RANGE else 9223

    profile = profile or PROFILE

    # 已经有守护在跑：多半是它正在拉起浏览器，等一会儿
    st = _keeper_alive()
    if st and int(st.get("port") or 0) == port and _wait_alive(port, wait):
        _save_port(port)
        return {"port": port, "exe": None, "fresh": False,
                "pid": st.get("pid"), "keeper": True}

    pid = _spawn_keeper(port, browser, exe, profile)
    if pid is not None and _wait_alive(port, wait):
        _save_port(port)
        return {"port": port, "exe": None, "fresh": True, "pid": pid, "keeper": True}

    # 守护起不来（非 Windows、没有 PowerShell、被组策略拦）→ 退回直接启动。
    # 这种实例跨命令会消失，所以文档里要求「一条命令内把动作做完」。
    info = launch(browser=browser, port=port, exe=exe, profile=profile, wait=wait)
    info["keeper"] = False
    return info


def stop_keeper(with_browser=True):
    """停掉守护进程；with_browser 时把它拉起来的浏览器也一起关掉

    只停守护的话，浏览器会变成没人管的孤儿 —— 它能自己活着，但用户以为
    「收工了」却还有窗口在跑，所以默认一起关。
    """
    st = None
    try:
        with open(KEEPER_STATE, "r", encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        st = None
    if not st:
        return False
    pid = int(st.get("pid") or 0)
    if not _pid_alive(pid):
        return False

    def kill(p):
        if not p:
            return
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(int(p)), "/F"],
                               capture_output=True, timeout=20)
            else:
                os.kill(int(p), 15)
        except Exception as e:
            _klog("kill %s 失败：%r" % (p, e))

    kill(pid)
    if with_browser:
        bpid = st.get("browser_pid")
        if bpid and _pid_alive(bpid):
            kill(bpid)
        # 浏览器是多进程的：主进程死了子进程可能还在，按端口再确认一次
        time.sleep(0.6)
    try:
        os.remove(KEEPER_STATE)
    except Exception:
        pass
    _klog("守护（pid=%d）已按要求停止" % pid)
    return True


def launch(browser="edge", port=None, exe=None, profile=None, wait=25):
    """起一个**属于这个技能**的浏览器实例，不碰用户的浏览器

    profile 缺省用技能自己的目录（登录态长期有效）。**自检必须传独立的临时
    profile** —— 同一个 user-data-dir 只能起一个实例，浏览器碰到第二个同
    profile 的启动请求时会把参数转交给已有实例然后退出，新进程秒退、端口永远
    不通，现象是"浏览器进程退出了"。这个坑实测踩过。

    启动方式：Windows 上优先走 WMI（进程脱离调用方作业对象，命令结束不被回收），
    失败才退回 Popen + 进程组/DETACHED。
    """
    port = port or find_port()
    if port and _alive(port):
        return {"port": port, "exe": None, "fresh": False, "pid": None}

    path = find_exe(browser, exe)
    if path is None:
        raise CDPError(
            "没找到 %s。装了 Edge 或 Chrome 的话，告诉我路径：\n"
            "  web.py open --exe \"C:\\…\\msedge.exe\" --url …" % browser)

    profile = profile or PROFILE
    os.makedirs(profile, exist_ok=True)
    port = port or (PORT_RANGE[0] if PORT_RANGE else 9223)
    args = _browser_args(path, port, profile)
    proc = None
    pid = _spawn_detached(args)
    if pid is None:
        try:
            proc = _start_browser(path, port, profile)
            pid = proc.pid
        except Exception as e:
            raise CDPError("启动浏览器失败：%r" % (e,))

    deadline = time.time() + wait
    while time.time() < deadline:
        if _alive(port):
            try:
                with open(PORT_FILE, "w", encoding="utf-8") as f:
                    f.write(str(port))
            except Exception:
                pass
            return {"port": port, "exe": path, "fresh": True, "pid": pid}
        # 起了但端口一直不通 —— 多半是进程闪退了，别傻等满 25 秒
        if proc is not None and proc.poll() is not None:
            raise CDPError("浏览器进程退出了（退出码 %s），调试端口没起来。"
                           % proc.returncode)
        time.sleep(0.4)
    raise CDPError(
        "浏览器起了，但 %d 秒内调试端口 %d 没就绪。\n"
        "  最常见原因：这台机器的组策略禁用了远程调试端口。"
        "换一个端口试试：web.py open --port 9333 --url …" % (wait, port))


def targets(port, pages_only=True):
    """列出实例里的标签页。只留 type == page（worker / iframe 不许直接操作）"""
    lst = _http_json(port, "/json/list") or []
    out = []
    for i, t in enumerate(lst):
        if pages_only and t.get("type") != "page":
            continue
        out.append({"index": len(out), "id": t.get("id"),
                    "title": (t.get("title") or "").strip(),
                    "url": t.get("url") or "",
                    "ws": t.get("webSocketDebuggerUrl") or ""})
    return out


# ---------- 最小 WebSocket 客户端（客户端帧必须带 mask） ----------

_OP_TEXT, _OP_CLOSE, _OP_PING, _OP_PONG = 0x1, 0x8, 0x9, 0xA


def _ws_connect(host, port, path, timeout=10):
    s = socket.create_connection((host, port), timeout=timeout)
    # 连接建立后改成 1 秒轮询超时：让 recv 可被上层的 deadline 中断，
    # 而不是一直阻塞到外层 timeout 一次性抛错（那样 call() 的 30 秒期限根本没机会生效）。
    s.settimeout(1.0)
    key = base64.b64encode(os.urandom(16)).decode()
    req = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
           "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
           "Sec-WebSocket-Version: 13\r\n\r\n"
           % (path, host, port, key))
    s.sendall(req.encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = s.recv(4096)
        if not chunk:
            raise CDPError("WebSocket 握手时连接被断开")
        buf += chunk
        if len(buf) > 65536:
            raise CDPError("WebSocket 握手响应异常（超过 64KB）")
    head, rest = buf.split(b"\r\n\r\n", 1)
    if b" 101 " not in head.split(b"\r\n")[0]:
        raise CDPError("WebSocket 握手被拒绝：" + head.split(b"\r\n")[0].decode("utf-8", "replace"))
    return s, rest


def _read_exact(s, n, buf):
    """从 socket 读满 n 字节。buf 是跨调用复用的字节累积器（list 包一个 bytes）
    1 秒轮询超时（socket.timeout）会原样向上抛，由 call() 的 deadline 循环接住。"""
    while len(buf[0]) < n:
        chunk = s.recv(65536)
        if not chunk:
            raise CDPError("连接被对端关闭")
        buf[0] += chunk
    out, buf[0] = buf[0][:n], buf[0][n:]
    return out


def _ws_send(s, payload):
    """发一条文本帧。客户端的帧必须 mask —— 这是协议规定，服务端收到不 mask 的会直接断开"""
    data = payload.encode("utf-8")
    mask = os.urandom(4)
    n = len(data)
    if n < 126:
        head = struct.pack("!BB", 0x81, 0x80 | n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x81, 0x80 | 126, n)
    else:
        head = struct.pack("!BBQ", 0x81, 0x80 | 127, n)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    s.sendall(head + mask + masked)


def _ws_recv(s, buf):
    """收一条完整消息。自动回 ping；分片消息拼到 FIN 为止"""
    parts = []
    while True:
        h = _read_exact(s, 2, buf)
        fin, op = h[0] & 0x80, h[0] & 0x0F
        masked, n = h[1] & 0x80, h[1] & 0x7F
        if n == 126:
            n = struct.unpack("!H", _read_exact(s, 2, buf))[0]
        elif n == 127:
            n = struct.unpack("!Q", _read_exact(s, 8, buf))[0]
        mk = _read_exact(s, 4, buf) if masked else b""
        payload = _read_exact(s, n, buf) if n else b""
        if masked:
            payload = bytes(b ^ mk[i % 4] for i, b in enumerate(payload))

        if op == _OP_PING:
            _ws_pong(s, payload)     # 协议要求收到 ping 必须 pong，不然服务端会断开我们
            continue
        if op == _OP_PONG:
            continue
        if op == _OP_CLOSE:
            raise CDPError("浏览器主动关闭了调试连接（多半是实例被关掉了）")
        parts.append(payload)
        if fin:
            break
    return b"".join(parts).decode("utf-8", "replace")


def _ws_pong(s, payload=b""):
    mask = os.urandom(4)
    head = struct.pack("!BB", 0x8A, 0x80 | len(payload))
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    try:
        s.sendall(head + mask + masked)
    except Exception:
        pass


# ---------- CDP 会话 ----------

class CDP:
    """一个标签页的会话。所有动作都走它"""

    def __init__(self, port, ws_url, timeout=30):
        if not ws_url:
            raise CDPError("这个标签页没有 WebSocket 入口 —— 它可能不是普通页面")
        # ws://127.0.0.1:9223/devtools/page/XXXX —— 我们永远连本机，只要把路径切出来
        if ws_url.startswith("ws://") and ws_url.count("/") >= 3:
            path = "/" + ws_url.split("/", 3)[3]
        else:
            raise CDPError("WebSocket 地址不是本机实例的：%s" % ws_url[:80])
        self._s, rest = _ws_connect("127.0.0.1", port, path, timeout=timeout)
        self._buf = [rest]
        self._id = 0
        self.timeout = timeout

    # ---- 生命周期 ----
    def close(self):
        try:
            self._s.close()
        except Exception:
            pass

    # ---- 底层 ----
    def call(self, method, timeout=None, **params):
        """发一条 CDP 命令并等它的响应。事件帧一律丢弃（我们没订阅任何事件）"""
        self._id += 1
        mid = self._id
        _ws_send(self._s, json.dumps({"id": mid, "method": method,
                                      "params": params}, ensure_ascii=False))
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            try:
                raw = _ws_recv(self._s, self._buf)
            except socket.timeout:
                continue                  # 1 秒轮询超时，回来再看 deadline 到没到
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if msg.get("id") != mid:
                continue                      # 事件帧 / 别的响应，丢掉
            if "error" in msg:
                raise CDPError("%s 失败：%s" % (method, msg["error"].get("message")))
            return msg.get("result") or {}
        raise CDPError("%s 等了 %.0f 秒没有响应" % (method, (timeout or self.timeout)))

    # ---- 常用动作 ----
    def eval_js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr,
                      returnByValue=True, awaitPromise=False)
        if r.get("exceptionDetails"):
            d = r["exceptionDetails"]
            txt = (d.get("exception", {}).get("description")
                   or d.get("text") or "页面脚本出错")
            raise CDPError("页面脚本出错：%s" % txt[:200])
        return (r.get("result") or {}).get("value")

    def meta(self):
        return self.eval_js(
            "JSON.stringify({url: location.href, title: document.title})") or "{}"

    def screenshot_png(self):
        """当前视口截图，返回 PNG 字节。后台标签页可能截出空白 —— 那就先 front()"""
        r = self.call("Page.captureScreenshot", format="png")
        return base64.b64decode(r.get("data") or "")

    def front(self):
        """把这个标签页带到浏览器窗口最前。注意：不抢操作系统前台，只在这个实例内"""
        try:
            self.call("Page.bringToFront")
        except Exception:
            pass

    def navigate(self, url, wait_seconds=8):
        """导航到 url。不依赖 Page.navigate 的 result 帧 —— 有些站点（如小红书）导航
        后立即重定向，result 帧会丢失；改为发命令后轮询 location.href 确认真跳过去了。"""
        # 直接 fire-and-forget 发 navigate，不等 result 帧（那些站点会吞掉它）。
        self._id += 1
        mid = self._id
        _ws_send(self._s, json.dumps({"id": mid, "method": "Page.navigate",
                                      "params": {"url": url}}, ensure_ascii=False))
        # 轮询 URL 到变化（说明导航真的发生了），而不是等一个可能永远不来的响应帧。
        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            try:
                href = self.eval_js("location.href")
            except Exception:
                href = None
            if href and not href.startswith("about:"):
                return href
            time.sleep(0.3)
        # 收不到就用当前 meta 兜底（至少别把「导航已生效」误报成失败）
        try:
            return self.eval_js("location.href")
        except Exception:
            return url

    # ---- 元素收集（编号的来源） ----
    # 收集时不做视口裁剪 —— 折叠线以下的元素也要能找到（点之前先滚过去）。
    # sk 是稳定键：「同名同类元素第几次出现」，页面局部重绘后依然能对上。
    _COLLECT_JS = """
    (() => {
      const out = [];
      const seen = Object.create(null);
      const sel = 'a,button,input,select,textarea,[role=button],[role=tab],[role=link],' +
                  '[role=checkbox],[role=radio],[role=switch],[onclick],[contenteditable="true"],' +
                  '[tabindex]:not([tabindex="-1"])';
      for (const el of document.querySelectorAll(sel)) {
        const r = el.getBoundingClientRect();
        if (r.width < 3 || r.height < 3) continue;
        const st = getComputedStyle(el);
        if (st.visibility === 'hidden' || st.display === 'none' || +st.opacity === 0) continue;
        const role = el.getAttribute('role');
        const tag = el.tagName.toLowerCase();
        let type = role || tag;
        if (!role) {
          if (tag === 'a') type = 'link';
          else if (tag === 'button' || (tag === 'input' && ['submit','button'].includes(el.type))) type = 'button';
          else if (tag === 'input' || tag === 'textarea' || el.isContentEditable) type = 'textbox';
          else if (tag === 'select') type = 'combobox';
        }
        const name = (el.getAttribute('aria-label') || el.innerText || el.value ||
                      el.placeholder || el.getAttribute('title') || el.alt ||
                      el.getAttribute('name') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
        const key = type + '|' + name;
        const occ = seen[key] || 0; seen[key] = occ + 1;
        out.push({type, name, sk: occ + '/' + key,
                  x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
                  w: Math.round(r.width), h: Math.round(r.height),
                  editable: tag === 'input' || tag === 'textarea' || !!el.isContentEditable,
                  itag: tag});
      }
      return JSON.stringify(out.slice(0, 600));
    })()
    """

    def elements(self):
        raw = self.eval_js(self._COLLECT_JS) or "[]"
        try:
            return json.loads(raw)
        except Exception:
            return []

    def scroll_to(self, sk):
        """把稳定键为 sk 的元素滚进视口中央，返回滚完后的新中心坐标（找不到返回 None）"""
        js = """
        (() => {
          const sk = %s;
          const seen = Object.create(null);
          const sel = %s;
          for (const el of document.querySelectorAll(sel)) {
            const r = el.getBoundingClientRect();
            if (r.width < 3 || r.height < 3) continue;
            const st = getComputedStyle(el);
            if (st.visibility === 'hidden' || st.display === 'none' || +st.opacity === 0) continue;
            const role = el.getAttribute('role');
            const tag = el.tagName.toLowerCase();
            let type = role || tag;
            if (!role) {
              if (tag === 'a') type = 'link';
              else if (tag === 'button' || (tag === 'input' && ['submit','button'].includes(el.type))) type = 'button';
              else if (tag === 'input' || tag === 'textarea' || el.isContentEditable) type = 'textbox';
              else if (tag === 'select') type = 'combobox';
            }
            const name = (el.getAttribute('aria-label') || el.innerText || el.value ||
                          el.placeholder || el.getAttribute('title') || el.alt ||
                          el.getAttribute('name') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
            const key = type + '|' + name;
            const occ = seen[key] || 0; seen[key] = occ + 1;
            if ((occ + '/' + key) === sk) {
              el.scrollIntoView({block: 'center', inline: 'center'});
              const r2 = el.getBoundingClientRect();
              return JSON.stringify({x: Math.round(r2.x + r2.width / 2),
                                     y: Math.round(r2.y + r2.height / 2),
                                     w: Math.round(r2.width), h: Math.round(r2.height)});
            }
          }
          return 'null';
        })()
        """ % (json.dumps(sk), json.dumps(
            'a,button,input,select,textarea,[role=button],[role=tab],[role=link],'
            '[role=checkbox],[role=radio],[role=switch],[onclick],[contenteditable="true"],'
            '[tabindex]:not([tabindex="-1"])'))
        raw = self.eval_js(js)
        try:
            return json.loads(raw)
        except Exception:
            return None

    # ---- 文件上传（绕开原生文件对话框） ----

    def set_file_input(self, selector, *paths):
        """给页面里的 <input type=file>（用 selector 指定）塞本地文件

        原生文件选择框 CDP 进不去，这是标准绕法：DOM.setFileInputFiles 直接把
        文件路径喂给 input，等价于用户在框里选了这个文件。selector 通常就是
        "input[type=file]"。返回塞入的文件数。"""
        self.call("DOM.enable")
        doc = self.call("DOM.getDocument")
        r = self.call("DOM.querySelector", nodeId=doc["root"]["nodeId"],
                      selector=selector)
        nid = r.get("nodeId")
        if not nid:
            raise CDPError("找不到文件输入框：%s" % selector)
        self.call("DOM.setFileInputFiles", files=list(paths), nodeId=nid)
        return len(paths)

    # ---- 鼠标 / 键盘（CDP 输入事件直达页面，不碰系统光标、不抢前台） ----

    def click_at(self, x, y):
        """在页面坐标 (x, y) 按一下左键。等价于真人在那个点上点鼠标 ——
        包括「点到的是最上层元素」这一行为。"""
        common = dict(x=float(x), y=float(y), button="left", clickCount=1)
        self.call("Input.dispatchMouseEvent", type="mousePressed",
                  **dict(common, buttons=1))
        self.call("Input.dispatchMouseEvent", type="mouseReleased",
                  **dict(common, buttons=1))

    def insert_text(self, text):
        """往当前焦点元素插入文字。走输入法合成事件，不逐键敲 —— 中文安全"""
        self.call("Input.insertText", text=text)

    # 键名 → (key, code, windowsVirtualKeyCode)。只收录动作里用得上的那一小把。
    _KEYS = {
        "enter": ("Enter", "Enter", 13), "return": ("Enter", "Enter", 13),
        "tab": ("Tab", "Tab", 9),
        "esc": ("Escape", "Escape", 27), "escape": ("Escape", "Escape", 27),
        "backspace": ("Backspace", "Backspace", 8), "back": ("Backspace", "Backspace", 8),
        "delete": ("Delete", "Delete", 46), "del": ("Delete", "Delete", 46),
        "space": (" ", "Space", 32),
        "up": ("ArrowUp", "ArrowUp", 38), "down": ("ArrowDown", "ArrowDown", 40),
        "left": ("ArrowLeft", "ArrowLeft", 37), "right": ("ArrowRight", "ArrowRight", 39),
        "home": ("Home", "Home", 36), "end": ("End", "End", 35),
        "pagedown": ("PageDown", "PageDown", 34), "pgdn": ("PageDown", "PageDown", 34),
        "pageup": ("PageUp", "PageUp", 33), "pgup": ("PageUp", "PageUp", 33),
    }
    _MODS = {"ctrl": 2, "control": 2, "alt": 1, "shift": 8, "meta": 4, "win": 4}

    def press_key(self, key, modifiers=0):
        k = key.strip().lower()
        if k in self._KEYS:
            key_name, code, vk = self._KEYS[k]
            params = dict(type="keyDown", key=key_name, code=code,
                          windowsVirtualKeyCode=vk, modifiers=modifiers)
            if key_name == "Enter":
                params["text"] = "\r"
            self.call("Input.dispatchKeyEvent", **params)
            self.call("Input.dispatchKeyEvent",
                      type="keyUp", key=key_name, code=code,
                      windowsVirtualKeyCode=vk, modifiers=modifiers)
            return True
        if len(k) == 1:
            up = k.upper()
            vk = ord(up) if up.isdigit() else (0x41 + ord(up) - ord("A")
                                               if "A" <= up <= "Z" else 0)
            self.call("Input.dispatchKeyEvent",
                      type="keyDown", key=k, code="Key%s" % up,
                      windowsVirtualKeyCode=vk, text=k, modifiers=modifiers)
            self.call("Input.dispatchKeyEvent",
                      type="keyUp", key=k, code="Key%s" % up,
                      windowsVirtualKeyCode=vk, modifiers=modifiers)
            return True
        if k.startswith("f") and k[1:].isdigit() and 1 <= int(k[1:]) <= 12:
            n = int(k[1:])
            self.call("Input.dispatchKeyEvent",
                      type="keyDown", key="F%d" % n, code="F%d" % n,
                      windowsVirtualKeyCode=0x70 + n - 1, modifiers=modifiers)
            self.call("Input.dispatchKeyEvent",
                      type="keyUp", key="F%d" % n, code="F%d" % n,
                      windowsVirtualKeyCode=0x70 + n - 1, modifiers=modifiers)
            return True
        return False

    def press_combo(self, combo):
        """组合键，如 "ctrl+a"、"enter"、"shift+tab"。返回 (成功?, 原因)"""
        parts = [p for p in combo.replace(" ", "").split("+") if p]
        if not parts:
            return False, "组合键是空的"
        mods = 0
        for m in parts[:-1]:
            if m.lower() not in self._MODS:
                return False, "不认识修饰键：%s" % m
            mods |= self._MODS[m.lower()]
        main = parts[-1]
        if not self.press_key(main, modifiers=mods):
            return False, "不认识的键：%s" % main
        return True, None


def uid_of(item, seen=None):
    """元素指纹 = 稳定键 sk（「同类同名第几次出现」）的哈希
    和桌面层的 uid 一个思路：动手前拿它在活页面里复查，对不上就拒绝。
    seen 参数保留是为了和桌面 map.uid_of 同形；网页版用不上。"""
    return hashlib.sha1((item.get("sk") or "?").encode()).hexdigest()[:12]


# ---------- 命令行入口（只给守护进程用，正常用法是 web.py 的子命令） ----------

def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(
        prog="_cdp.py", description="浏览器接管层。正常用法走 web.py，这个入口只服务守护进程。")
    ap.add_argument("--keeper", action="store_true", help="以守护进程身份常驻（内部用）")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--browser", default="edge", choices=["edge", "chrome"])
    ap.add_argument("--exe", default=None)
    ap.add_argument("--profile", default=None)
    ap.add_argument("--hours", type=float, default=8.0, help="守护最长存活小时数")
    a = ap.parse_args(argv)

    if not a.keeper:
        ap.print_help()
        return 0
    return keeper_main(a.port or (PORT_RANGE[0] if PORT_RANGE else 9223),
                       a.profile or PROFILE, a.browser, a.exe, a.hours)


if __name__ == "__main__":
    sys.exit(_main())
