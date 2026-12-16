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

"""环境诊断：能不能跑、缺什么、去哪开

和 selftest.py 的分工（两个别搞混）：
  doctor.py    静态诊断。只看环境，不碰任何窗口，几秒钟出结果。
               重点是**指路** —— 每一项不过关都告诉你具体去哪儿开什么、
               给哪个进程开。报个红叉然后让人自己猜，等于没诊断。
  selftest.py  端到端验收。真的起一个自检靶子，点它、往里打字、读回来，
               证明整条链路在这台机器上真的通。

  顺序：先跑 doctor 把环境弄对，再跑 selftest 验收。

用法：
  python doctor.py                     诊断本机
  python doctor.py --window "微信"     顺便诊断这个窗口能不能操作
  python doctor.py --json              给程序读
"""

import argparse
import ctypes
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import _win  # noqa: E402

ROWS = []
ICON = {"ok": "✅", "warn": "⚠", "bad": "❌"}


def say(level, name, detail, fix=None):
    ROWS.append({"level": level, "name": name, "detail": detail, "fix": fix})


def _pad(s, width):
    """按**显示宽度**补空格：中文占 2 格

    直接用 %-10s 是按字符数补的，"权限"（2 字）会和"输入法浮窗"（5 字）
    对不齐，整列看着歪。
    """
    w = sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(s))
    return str(s) + " " * max(0, width - w)


# ---------- 小工具：读系统信息 ----------

def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return None


def _locked():
    """锁屏了就什么都做不了（拿不到 input desktop）"""
    try:
        u = ctypes.windll.user32
        u.OpenInputDesktop.restype = ctypes.c_void_p
        u.OpenInputDesktop.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        h = u.OpenInputDesktop(0, False, 0x0100)      # DESKTOP_READOBJECTS
        if h:
            u.CloseDesktop(ctypes.c_void_p(h))
            return False
        return True
    except Exception:
        return None


def _integrity_of(pid):
    """进程的完整性级别（低/中/高/系统）

    Windows 上没有 macOS 那种 TCC 授权，但有一道等效的墙：**UIPI**。
    一个普通权限的进程没法给"以管理员身份运行"的进程发 UI 消息 ——
    UIA 的语义动作（Invoke 之类）会被系统静默拦掉，鼠标事件则照常有效。
    所以"目标程序提权了没有"是必须查的一件事：不查的话，用户会遇到
    "点不动，但也不报错"，查半天查不出原因。
    """
    try:
        k = ctypes.windll.kernel32
        adv = ctypes.windll.advapi32
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        TOKEN_QUERY = 0x0008
        TokenIntegrityLevel = 25

        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return None
        try:
            adv.OpenProcessToken.restype = ctypes.c_int
            adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                             ctypes.POINTER(ctypes.c_void_p)]
            tok = ctypes.c_void_p()
            if not adv.OpenProcessToken(ctypes.c_void_p(h), TOKEN_QUERY,
                                        ctypes.byref(tok)):
                return None
            try:
                adv.GetTokenInformation.restype = ctypes.c_int
                adv.GetTokenInformation.argtypes = [
                    ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                    ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
                need = ctypes.c_uint(0)
                adv.GetTokenInformation(tok, TokenIntegrityLevel, None, 0,
                                        ctypes.byref(need))
                if need.value <= 0:
                    return None
                buf = ctypes.create_string_buffer(need.value)
                if not adv.GetTokenInformation(tok, TokenIntegrityLevel, buf,
                                               need, ctypes.byref(need)):
                    return None
                # TOKEN_MANDATORY_LABEL { SID_AND_ATTRIBUTES Label; }
                sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
                if not sid:
                    return None
                adv.GetSidSubAuthorityCount.restype = ctypes.c_void_p
                adv.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
                cnt = adv.GetSidSubAuthorityCount(sid)
                if not cnt:
                    return None
                n = ctypes.cast(cnt, ctypes.POINTER(ctypes.c_ubyte))[0]
                adv.GetSidSubAuthority.restype = ctypes.c_void_p
                adv.GetSidSubAuthority.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                rid_p = adv.GetSidSubAuthority(sid, max(0, n - 1))
                if not rid_p:
                    return None
                rid = ctypes.cast(rid_p, ctypes.POINTER(ctypes.c_uint))[0]
                return {0x0000: "低", 0x1000: "中", 0x2000: "高",
                        0x3000: "系统"}.get(rid, "未知")
            finally:
                k.CloseHandle(tok)
        finally:
            k.CloseHandle(ctypes.c_void_p(h))
    except Exception:
        return None


# 类名特征 → 是哪家输入法。顺序有意义：先匹配到的算数。
IME_HINTS = (
    ("BaiduPinyin", "百度输入法"),
    ("BAIDU_CLASS_IME", "百度输入法"),
    ("QQPinyin", "QQ 拼音"),
    ("SogouPY", "搜狗输入法"),
    ("SOUI_", "搜狗输入法"),
    ("_qianqian", "千千输入法"),
)


def _ime_floats():
    """找输入法浮窗，按「哪一家 + 多少个」汇总。这类窗口的自动化接口经常半天不响应

    实测过一次：前台有百度输入法浮窗时，用 UIA 的"列出所有顶层窗口"
    整整卡了 60 秒，而同一份列表换成 Win32 枚举只要几毫秒。
    我们已经绕开了那个坑，但用户还是值得知道这件事 —— 因为别的工具没有。

    注意这里**故意不用 UIA**：读个类名而已，Win32 的 GetClassNameW 是纯本地调用。
    一换成"把窗口转成 UIA 控件再问它的类名"，就会去激活对方的自动化接口 ——
    而我们要找的恰恰就是那些接口不响应的窗口，等于主动去踩坑。

    返回 [(厂家, 窗口数, 类名示例)]，按窗口数从多到少。
    """
    hits = {}          # 厂家 → [数量, 类名集合]
    try:
        u = ctypes.windll.user32
        u.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                    ctypes.c_int]
        for h in _win.top_handles(include_hidden=True, skip_tool=False):
            # 每次新建 buffer，别复用。GetClassNameW 失败时不保证写入 buffer，
            # 复用的话上一次窗口的类名会留在里面 —— 会凭空造出假阳性。
            # 顺手用返回值判一下，比猜 buffer 里的内容可靠。
            cls_buf = ctypes.create_unicode_buffer(256)
            if u.GetClassNameW(ctypes.c_void_p(h), cls_buf, 256) <= 0:
                continue
            cls = cls_buf.value or ""
            for hint, vendor in IME_HINTS:
                if hint in cls:
                    slot = hits.setdefault(vendor, [0, set()])
                    slot[0] += 1
                    slot[1].add(cls[:28])
                    break
    except Exception:
        pass
    return sorted(((v, n, sorted(k)) for v, (n, k) in hits.items()),
                  key=lambda x: -x[1])


def _classify(cls):
    """读不出控件时，猜是哪一类软件，并给出该走哪条路"""
    c = cls or ""
    if c == "ApplicationFrameWindow":
        # 所有「商店应用 / UWP」都是这个外壳：设置、计算器、照片、Store 本身……
        # 实测过一次：设置窗口在后台时读出来是 0 个控件，切到前台立刻变成 73 个。
        # 系统会把看不见的 UWP 挂起，连承载内容的子窗口一起销毁 ——
        # 所以这不是"读不出来"，是"当时真的没有"。
        return ("商店应用（设置、计算器、照片这类）", [
            "这类程序在**后台时会被系统挂起**，内容窗口直接销毁 —— 一个控件都读不到。",
            "先切到前台再读：act.py activate --window \"设置\"，然后重新跑 map.py。",
            "实测同一台机器：后台 0 个控件，切到前台 73 个。",
        ])
    if "Chrome_WidgetWin" in c or "Chrome_Render" in c or "MozillaWindow" in c:
        return ("Chromium 内核（浏览器 / Electron 应用）", [
            "这类程序默认只把窗口外壳交给自动化，页面里的按钮读不到。",
            "两条路：① 视觉路线 —— map.py --shot 会给出带编号框的截图，",
            "   照着编号点；② 键盘路线 —— 网页应用基本都支持 Tab / 回车，",
            "   act.py key --press 比鼠标可靠得多。",
        ])
    if "Qt" in c:
        return ("Qt 界面（微信、部分国产软件）", [
            "Qt 默认不把控件树暴露出来（微信整棵树只有两三个节点）。",
            "优先找键盘操作方式：这类软件通常能用 Tab 走完整个界面，",
            "用 act.py key 依次按，比在图上猜坐标稳得多。",
        ])
    if "CabinetWClass" in c or "ExploreWClass" in c:
        return ("系统文件管理窗口", [
            "先用 act.py activate 把它切到前台，再读一次 —— 后台的窗口常常读不全。",
        ])
    return ("自绘界面，或者权限不对等", [
        "三种可能，按这个顺序排除：",
        "① 它不在前台 —— 先 act.py activate 切过去，再读一次；",
        "② 界面是自绘的（没有标准控件，读不出来）；",
        "③ 它的权限比脚本高（见上面「权限」那一项）。",
        "排除 ② 的办法：用管理员权限重跑本脚本，还是读不出就是自绘。",
    ])


# ---------- 各项检查 ----------

def check_basics():
    import platform
    say("ok", "解释器",
        "Python %s（%s）" % (platform.python_version(), sys.executable))
    # 版本比较必须转成整数元组再比。
    # platform.python_version_tuple() 给的是字符串 ('3','13','14')，
    # 直接和 ('3','8') 比是按字典序 —— '13' < '8' 成立（因为 '1' < '8'），
    # 于是 3.13 会被判成"太旧"。这个坑真踩过。
    try:
        ver = tuple(int(x) for x in platform.python_version_tuple()[:2])
    except Exception:
        ver = (99, 99)
    if ver < (3, 8):
        say("bad", "Python 版本",
            "当前 %s，太旧了。" % platform.python_version(),
            "装个 3.10 以上的 Python，用它重跑本脚本。")

    uia_v, pil_v = None, None
    try:
        import uiautomation as _u
        uia_v = getattr(_u, "__version__", "已装")
    except Exception:
        pass
    try:
        from PIL import Image
        pil_v = getattr(Image, "__version__", "已装")
    except Exception:
        pass

    if uia_v is None or pil_v is None:
        miss = []
        if uia_v is None:
            miss.append("uiautomation")
        if pil_v is None:
            miss.append("pillow")
        say("bad", "依赖", "缺 %s。" % "、".join(miss),
            "在你**实际要用来跑脚本的**那个 Python 里装：\n"
            "    %s -m pip install %s"
            % (sys.executable, " ".join(miss)))
    else:
        say("ok", "依赖", "uiautomation %s ｜ Pillow %s" % (uia_v, pil_v))


def check_dpi():
    try:
        _win.setup_dpi()
        sw, sh = _win.screen_size()
        scale = _win.dpi_scale()
    except Exception as e:
        say("bad", "DPI", "读不到显示信息：%r" % e)
        return
    aligned = _win.DPI_MODE == "aware"
    if aligned:
        say("ok", "坐标系",
            "缩放 %.2f×，主屏 %d×%d，进程已设 DPI 感知 —— "
            "控件坐标 / 截图像素 / 鼠标坐标三者对齐。" % (scale, sw, sh))
    else:
        say("warn", "坐标系",
            "拿不到 DPI 感知（缩放 %.2f×）。" % scale,
            "老系统上会退化成逻辑坐标，点击可能偏一半。\n"
            "  临时办法：把显示缩放调成 100%% 再跑。")


def check_monitors():
    try:
        u = ctypes.windll.user32
        n = u.GetSystemMetrics(80)          # SM_CMONITORS
        vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
        vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    except Exception as e:
        say("warn", "显示器", "读不到：%r" % e)
        return
    if n <= 1:
        say("ok", "显示器", "1 个屏幕，桌面范围 (%d,%d)–(%d,%d)"
            % (vx, vy, vx + vw, vy + vh))
    else:
        say("warn", "显示器",
            "%d 个屏幕，桌面拼成 (%d,%d)–(%d,%d)（坐标是拼起来的虚拟桌面，"
            "副屏可能是负坐标）。" % (n, vx, vy, vx + vw, vy + vh),
            "跨屏操作前先跑 map.py 确认目标窗口落在哪个坐标段，\n"
            "  别拿一个屏幕的坐标去点另一个屏幕。")


def check_permission():
    admin = _is_admin()
    integ = _integrity_of(os.getpid()) or "读不出"
    # 主判断用 IsUserAnAdmin，完整性级别只作参考。
    # 光看完整性会说出"普通权限（级别：高）"这种自相矛盾的话 ——
    # 有些运行环境（沙箱、带着提权 token 但不是管理员的进程）就是这样。
    if admin:
        say("ok", "权限", "当前以管理员身份运行（完整性级别：%s）。" % integ)
        return
    say("warn", "权限",
        "当前不是管理员（完整性级别：%s）。" % integ,
        "绝大多数程序不用提权就能操作，只有一个例外：\n"
        "  目标程序如果是「以管理员身份运行」的，Windows 的 UIPI 机制会\n"
        "  拦掉语义动作 —— 点不动，而且不报错（最难查的那种）。\n"
        "  要操作那种程序：右键你的终端 / Python →「以管理员身份运行」，\n"
        "  然后在那个窗口里重新跑脚本。\n"
        "  注意权限不对等是双向的：提权之后有些普通程序的窗口反而读不到了。\n"
        "  所以别一上来就提权 —— 先不提权试，点不动了再说。")


def check_screen_state():
    if _locked() is True:
        say("bad", "屏幕状态", "当前是锁屏状态。",
            "锁屏时窗口枚举、截图、点击全都不正常。\n"
            "  解锁后重新跑本脚本 —— 这是最容易忽略、也最容易误判成「脚本坏了」的一条。")
    else:
        say("ok", "屏幕状态", "桌面可见，没有锁屏。")


def check_ime():
    vendors = _ime_floats()
    if not vendors:
        say("ok", "输入法浮窗", "没有检测到会捣乱的输入法浮窗。")
        return
    total = sum(n for _, n, _ in vendors)
    if len(vendors) == 1:
        who = "全部来自%s" % vendors[0][0]
    else:
        who = "来自%s" % "、".join("%s（%d 个）" % (v, n) for v, n, _ in vendors)
    # 别把窗口逐个列出来。百度输入法这类软件真的会注册上百个顶层窗口
    # （实测 115 个），逐条列举只会让人以为 "检测到一堆异常" ——
    # 数字本身没问题，是报告方式在制造误会。
    say("warn", "输入法浮窗",
        "共 %d 个，%s。这类窗口的自动化接口经常长时间不响应。" % (total, who),
        "这就是「枚举窗口」偶尔卡几十秒的真凶：一个不响应的浮窗，就能把\n"
        "  整条枚举拖死。本工具已经绕开了这条路径（改用 Win32 枚举，毫秒级），\n"
        "  不影响使用。\n"
        "  但如果你在**别的**工具上也遇到「卡住几十秒」，先把输入法切成英文再试。")


def check_gate():
    try:
        import guard
        p = guard.load_policy()
    except Exception as e:
        say("warn", "权限闸门", "读不到策略：%r" % e)
        return
    say("ok", "权限闸门",
        "模式 %s ｜ 黑名单 %d 个程序 ｜ 危险词 %d+%d+%d 个 ｜ 动作留痕 %s"
        % (p.get("mode"), len(p.get("app_deny", [])),
           len(p.get("danger_high", [])), len(p.get("danger_mid", [])),
           len(p.get("danger_low", [])),
           "开" if p.get("shot_before_action") else "关"))


def check_browser_cdp():
    """浏览器实例（web.py 的后端）在不在、好不好。没有实例**不算故障** ——
    浏览器操作是可选项，没用到网页自动化的人不需要装它。"""
    try:
        import _cdp
    except Exception as e:
        say("warn", "浏览器层", "加载失败：%r" % e)
        return
    port = _cdp.find_port()
    if not port:
        say("ok", "浏览器实例",
            "没有在跑（不用网页自动化就不需要它）",
            "要用时起一个：python web.py open --url \"https://…\"\n"
            "  实例是独立 profile，登录一次长期有效；不影响你正开着的浏览器。")
        return
    n = len(_cdp.targets(port))
    say("ok", "浏览器实例", "端口 %d 在跑，%d 个标签页（web.py 直接可用）" % (port, n))


def check_ocr():
    """OCR 是可选能力：没装不算故障，只告诉人去哪装"""
    try:
        import ocr
    except Exception as e:
        say("warn", "OCR 兜底", "加载失败：%r" % e)
        return
    eng = ocr.available()
    if eng:
        say("ok", "OCR 兜底", "引擎 %s 就绪（控件树读不到文字的界面用它）" % eng)
    else:
        say("ok", "OCR 兜底",
            "未安装（可选能力，不影响其它功能）",
            "要用时装：python -m pip install rapidocr-onnxruntime")


def check_data_dir():
    import guard
    d = guard.HOME
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".doctor-probe")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        say("ok", "数据目录", "%s 可读可写（策略、留痕、快照都放这儿）" % d)
    except Exception as e:
        say("bad", "数据目录", "写不进去：%r" % e,
            "这通常是被安全软件拦了。把 %s 加进白名单，\n"
            "  或者手动建好这个目录再跑。" % d)


def _window_vitals(win):
    """窗口的 handle / 是不是前台 / 是不是还活着

    「是不是前台」值得单独查一项：后台窗口常常读不全，UWP 更是后台直接
    读成 0 个。不把这条摆出来，用户会以为"这个软件读不出来"，
    其实只是"它现在没在前台"。
    """
    info = {"handle": getattr(win, "NativeWindowHandle", 0), "fg": None}
    try:
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        fg = u.GetForegroundWindow()
        info["fg"] = bool(fg) and int(fg) == int(info["handle"])
    except Exception:
        pass
    return info


def diagnose_window(title):
    """诊断某个具体窗口能不能操作 —— 这是最常卡住用户的地方"""
    try:
        win = _win.find_window(name=title)
    except Exception as e:
        say("bad", "目标窗口", "找窗口时出错：%r" % e)
        return
    if win is None:
        say("bad", "目标窗口", "找不到标题含「%s」的窗口。" % title,
            "先跑 python map.py 看现在屏幕上到底有哪些窗口 ——\n"
            "  标题要能对上，注意别把括号/空格漏了。")
        return

    name = (win.Name or "").strip()[:28]
    cls = getattr(win, "ClassName", "") or ""
    pid = getattr(win, "ProcessId", 0)
    vit = _window_vitals(win)

    # 控件树读不读得出
    try:
        cs = _win.walk_controls(win, max_depth=6, limit=200)
    except Exception:
        cs = []

    # 权限对不对等
    mine = _integrity_of(os.getpid())
    theirs = _integrity_of(pid)
    perm_note = ""
    if mine and theirs:
        rank = {"低": 0, "中": 1, "高": 2, "系统": 3}
        if rank.get(theirs, 1) > rank.get(mine, 1):
            perm_note = ("它跑在「%s」完整性级别，比你（%s）高 —— "
                         "UIPI 会拦掉语义动作。" % (theirs, mine))

    if cs:
        sample = "、".join("%s「%s」" % (c["type"], c["name"][:10])
                          for c in cs[:3] if c["name"]) or "（都没有名字）"
        detail = "读得出 %d 个控件，例如 %s" % (len(cs), sample)
        if perm_note:
            say("warn", "目标窗口「%s」" % name, detail + "。" + perm_note,
                "控件读得到、但语义动作可能被拦。先用 act.py click --ref N 试，\n"
                "  点不动的话把脚本也提到管理员权限再跑。")
        elif vit["fg"] is False:
            say("ok", "目标窗口「%s」" % name,
                detail + "（它现在不在前台，读到的可能不全。）")
        else:
            say("ok", "目标窗口「%s」" % name, detail)
        return

    # 一个控件都读不到 —— 先看是不是「不在前台 / 被挂起」，
    # 这一条最好排、也最常见，先把它排掉再谈自绘和权限。
    kind, tips = _classify(cls)
    msg = "读不出控件（类名 %s → %s）。" % (cls or "未知", kind)
    if vit["fg"] is False:
        msg += "它现在不在前台。"
    if perm_note:
        msg += perm_note
    say("warn", "目标窗口「%s」" % name, msg, "\n  ".join(tips))


def scan_windows(max_windows=14):
    """一键体检：把屏幕上所有可见顶层窗口批量诊断一遍，出「哪些软件能被代操作」清单

    每个窗口走一遍 diagnose_window 的同款判定，但输出收敛成一行一个：
    桌面层可用 / 需先切前台 / 网页壳（走 web.py）/ 自绘（走 vision.py）。
    转换有预算上限（_win 的设计），不会因为某个慢窗口卡死整条扫描。
    """
    wins = _win.list_windows()
    if not wins:
        say("warn", "批量扫描", "屏幕上没有可见窗口。")
        return
    rows = []
    for w in wins[:max_windows * 2]:      # 多取一倍备选，凑满 max_windows 个有效行
        title = (w.get("title") or "").strip()
        cls = w.get("class") or ""
        if not title:
            continue
        try:
            win = _win.control_from_handle(w["handle"])
        except Exception:
            win = None
        kind, _tips = _classify(cls)
        n = -1
        fg = None
        if win is not None:
            try:
                cs = _win.walk_controls(win, max_depth=4, limit=80)
                n = len(cs)
            except Exception:
                n = 0
            vit = _window_vitals(win)
            fg = vit["fg"]
        rows.append((title, cls, kind, n, fg))
        if len(rows) >= max_windows:
            break

    print("")
    print("批量体检 —— 屏幕上 %d 个窗口的操作性（最多看 %d 个）" % (len(rows), max_windows))
    print("%-30s %-22s %s" % ("窗口", "类别", "结论"))
    bucket = {"desktop": 0, "fg": 0, "web": 0, "vision": 0, "unknown": 0}
    for title, cls, kind, n, fg in rows:
        t = title[:28]
        if n > 10:
            verdict = "✅ 桌面层可用（map.py / act.py）"
            bucket["desktop"] += 1
        elif n > 0:
            verdict = "⚠️ 只读出外壳，多半走 web.py / vision.py"
            bucket["web"] += 1
        else:
            if "Qt" in kind:
                verdict = "👁 Qt 自绘 → 走视觉层（vision.py map）"
                bucket["vision"] += 1
            elif "Chromium" in kind or "Mozilla" in kind:
                verdict = "🌐 网页壳 → 走网页层（web.py）"
                bucket["web"] += 1
            elif fg is False:
                verdict = "⏸ 不在前台 —— 先切前台再判（act.py activate）"
                bucket["fg"] += 1
            else:
                verdict = "❓ 读不到且类别未知 —— doctor.py --window 单查"
                bucket["unknown"] += 1
        print("%-30s %-22s %s" % (t, (kind or cls or "未知")[:20], verdict))
    print("-" * 80)
    print("小结：桌面层 %d · 需切前台 %d · 网页壳 %d · 视觉层 %d · 待单查 %d"
          % (bucket["desktop"], bucket["fg"], bucket["web"],
             bucket["vision"], bucket["unknown"]))
    print("提示：网页类窗口请用 web.py（CDP），自绘类用 vision.py（OCR）——")
    print("      三层分工见 SKILL.md「零、先认清边界」。")


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · 环境诊断")
    ap.add_argument("--window", metavar="TITLE", help="顺便诊断这个窗口能不能操作")
    ap.add_argument("--scan", action="store_true",
                    help="批量体检：屏幕上所有窗口挨个判「能不能被代操作、走哪一层」")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.scan:
        check_basics()
        check_dpi()
        scan_windows()
        return

    check_basics()
    check_dpi()
    check_monitors()
    check_permission()
    check_screen_state()
    check_ime()
    check_gate()
    check_data_dir()
    check_browser_cdp()
    check_ocr()
    if args.window:
        diagnose_window(args.window)

    bad = [r for r in ROWS if r["level"] == "bad"]
    warn = [r for r in ROWS if r["level"] == "warn"]

    if args.json:
        print(json.dumps({"checks": ROWS, "bad": len(bad), "warn": len(warn)},
                         ensure_ascii=False, indent=2))
        sys.exit(1 if bad else 0)

    print("桌面代操作 · 环境诊断")
    print("=" * 62)
    for r in ROWS:
        print("  %s  %s  %s" % (ICON[r["level"]], _pad(r["name"], 13),
                                r["detail"]))
        if r["fix"]:
            for line in r["fix"].split("\n"):
                print("  %s%s" % (" " * 20, line))
    print("-" * 62)

    if bad:
        print("结论：还差点东西，先把上面标 ❌ 的按提示弄好。")
        print("弄完再跑一次：python doctor.py")
    elif warn:
        print("结论：可以跑。上面标 ⚠️ 的不影响正常使用，遇到怪问题再回来看。")
        print("下一步：python selftest.py    （跑一遍完整闭环，确认真的能用）")
    else:
        print("结论：环境没问题。")
        print("下一步：python selftest.py    （跑一遍完整闭环，确认真的能用）")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
