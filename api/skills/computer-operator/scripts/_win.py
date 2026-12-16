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

"""桌面控制公共底层（Windows）

这里只放四件事，其它脚本都靠它：
  1. DPI 上下文 —— 让 UIA 坐标、截图坐标、鼠标坐标处在同一套坐标系里
  2. 坐标换算 —— 物理像素 ↔ 逻辑像素（缩放的坑全在这）
  3. 剪贴板 —— 纯 ctypes，零第三方依赖，中文稳
  4. 窗口/控件枚举 —— 把 UIA 那棵又深又乱的树压成模型看得懂的列表

坐标系约定（重要，改代码前先读）：
  · 本模块启动时把进程设为 Per-Monitor-DPI-Aware。
    这样一来：uiautomation 给的矩形 = 物理像素，ImageGrab 截的图 = 物理像素，
    SetCursorPos 收的也是物理像素 —— 三者天然对齐。
    实测 2560x1600 @ 200% 缩放下零误差。
  · 如果拿不到 DPI 感知（老系统），脚本会退化为"逻辑坐标"，此时必须用
    to_physical() 换算后才能去点屏幕，否则会点到一半的位置。
"""

import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

# ---------- 1. DPI ----------

DPI_MODE = "unknown"          # "aware" | "unaware"
_SCALE = 1.0


def setup_dpi():
    """把进程设成 DPI 感知，越新越好。返回是否成功"""
    global DPI_MODE
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2（Win8.1+）
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        DPI_MODE = "aware"
        return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        DPI_MODE = "aware"
        return True
    except Exception:
        DPI_MODE = "unaware"
        return False


def dpi_scale():
    """主显示器缩放倍数（1.0 / 1.25 / 1.5 / 2.0 …）"""
    global _SCALE
    if _SCALE != 1.0:
        return _SCALE
    try:
        hdc = ctypes.windll.user32.GetDC(None)
        px = ctypes.windll.gdi32.GetDeviceCaps(ctypes.c_void_p(hdc), 88)  # LOGPIXELSX
        ctypes.windll.user32.ReleaseDC(None, ctypes.c_void_p(hdc))
        _SCALE = round(px / 96.0, 2)
    except Exception:
        _SCALE = 1.0
    return _SCALE


def screen_size():
    """物理像素下的屏幕尺寸 (w, h)"""
    u = ctypes.windll.user32
    return (u.GetSystemMetrics(0), u.GetSystemMetrics(1))


def to_physical(x, y):
    """逻辑坐标 → 物理坐标。已 DPI 感知时原样返回"""
    if DPI_MODE == "aware":
        return (int(x), int(y))
    s = dpi_scale()
    return (int(round(x * s)), int(round(y * s)))


def to_logical(x, y):
    """物理坐标 → 逻辑坐标。已 DPI 感知时原样返回"""
    if DPI_MODE == "aware":
        return (int(x), int(y))
    s = dpi_scale()
    return (int(round(x / s)), int(round(y / s)))


# ---------- 2. uiautomation 延迟导入 ----------
# 单独包一层，没装的时候给一句人话，而不是抛 traceback。

_uia = None
_uia_err = None


def uia():
    global _uia, _uia_err
    if _uia is not None:
        return _uia
    if _uia_err is not None:
        raise _uia_err
    try:
        import uiautomation as _m
        _m.SetGlobalSearchTimeout(1.5)
        _uia = _m
        return _uia
    except Exception as e:                                  # pragma: no cover
        _uia_err = RuntimeError(
            "缺少 uiautomation 依赖。装法：pip install uiautomation\n原始错误：%r" % e)
        raise _uia_err


# ---------- 3. 剪贴板（纯 ctypes） ----------
# 中文输入走 SendKeys 常常被输入法截走，剪贴板是最稳的路径。

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_ptrs_ready = False


def _init_clip_ptrtypes():
    global _ptrs_ready
    if _ptrs_ready:
        return
    k, u = ctypes.windll.kernel32, ctypes.windll.user32
    # 64 位下句柄是 8 字节，不声明 restype 会被截成 int32 → access violation
    k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    k.GlobalFree.argtypes = [ctypes.c_void_p]
    u.GetClipboardData.argtypes = [ctypes.c_uint]
    u.GetClipboardData.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u.SetClipboardData.restype = ctypes.c_void_p
    _ptrs_ready = True


def clip_set(text, retries=8):
    """写剪贴板。返回 True/False。剪贴板可能被别的进程占着，所以重试几次"""
    _init_clip_ptrtypes()
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    data = text.encode("utf-16-le") + b"\x00\x00"
    for _ in range(retries):
        if not u.OpenClipboard(None):
            time.sleep(0.08)
            continue
        try:
            u.EmptyClipboard()
            h = k.GlobalAlloc(_GMEM_MOVEABLE, len(data))
            if not h:
                return False
            p = k.GlobalLock(h)
            ctypes.memmove(p, data, len(data))
            k.GlobalUnlock(h)
            u.SetClipboardData(_CF_UNICODETEXT, h)
            return True
        except Exception:
            return False
        finally:
            u.CloseClipboard()
    return False


def clip_get(retries=8):
    """读剪贴板文本，读不到返回 None"""
    _init_clip_ptrtypes()
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    for _ in range(retries):
        if not u.OpenClipboard(None):
            time.sleep(0.08)
            continue
        try:
            h = u.GetClipboardData(_CF_UNICODETEXT)
            if not h:
                return None
            p = k.GlobalLock(h)
            s = ctypes.wstring_at(p)
            k.GlobalUnlock(h)
            return s
        except Exception:
            return None
        finally:
            u.CloseClipboard()
    return None


# ---------- 4. 窗口 / 控件 ----------

# 那些看不见但占着顶层位置的系统窗口，一律过滤掉，别污染列表
_JUNK_CLASS = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
               "Windows.UI.Core.CoreWindow", "ApplicationFrameWindow.Provider",
               "MsgrIMEWindowClass", "TXGuiFoundation", "GPUISkin")
# 输入法浮窗：会不停冒出来，且从不含用户想操作的东西
_JUNK_PREFIX = ("BAIDU_CLASS_IME", "BaiduPinyin_", "SOUI_", "QQPinyin",
                "SogouPY", "Default IME", "_qianqian")


# ---------- 4a. 顶层窗口：先拿句柄，按需再转 UIA ----------
# 这一步是整套工具最容易踩的坑，单独说清楚。
#
# 直觉做法是 a.GetRootControl().GetChildren() 直接拿窗口控件列表。**别这么干**：
# 那个调用会为屏幕上**每一个**顶层窗口创建 UIA provider，只要其中有一个
# 反应慢（输入法浮窗、讲述人辅助窗口是常客），整条调用就被拖住。
# 实测本机：前台有百度输入法浮窗时，GetChildren() 整整卡了 60.19 秒；
# 而同一份列表换成 EnumWindows 枚举只要几毫秒。更糟的是它还可能
# 静默地少返回几个窗口 —— 你以为"屏幕上就这些"，其实不是。
#
# 所以规矩是：**先拿句柄，用到哪个才把哪个转成 UIA 控件**。
# 能列出一堆窗口 ≠ 要立刻去问每个窗口的细节。

_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000
# 一次搜索最多把多少个候选转成 UIA 控件。
# 这个数存在的意义是"给最坏情况封顶"：转 UIA 会去激活对方的自动化接口，
# 遇到不响应的窗口就可能卡住，不设上限的话一次"找不到"能拖成几分钟。
_UIA_SCAN_BUDGET = 40
_WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                  ctypes.c_void_p)
_alive_procs = []          # 保住 EnumWindows 回调的引用，否则会被 GC 掉
_enum_ready = False


def _init_enum():
    global _enum_ready
    if _enum_ready:
        return
    u = ctypes.windll.user32
    u.EnumWindows.argtypes = [_WNDENUMPROC, ctypes.c_void_p]
    u.EnumWindows.restype = ctypes.c_bool
    u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    u.IsWindowVisible.restype = ctypes.c_bool
    u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.GetWindowLongW.restype = ctypes.c_long
    u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                 ctypes.c_int]
    u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p,
                                           ctypes.POINTER(ctypes.c_uint)]
    u.GetWindowThreadProcessId.restype = ctypes.c_uint
    u.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.RECT)]
    _enum_ready = True


def top_handles(include_hidden=False, skip_tool=True):
    """顶层窗口句柄清单。纯 Win32 枚举，毫秒级，不受对方进程响应速度影响"""
    _init_enum()
    u = ctypes.windll.user32
    found = []

    def cb(hwnd, _lp):
        try:
            if not include_hidden and not u.IsWindowVisible(hwnd):
                return True
            if skip_tool and not include_hidden:
                ex = u.GetWindowLongW(hwnd, _GWL_EXSTYLE)
                # tool window = 浮窗/辅助窗（输入法候选框、讲述人助手都在这一档）。
                # 带 APPWINDOW 的除外 —— 那种是真窗口，只是自己声明成了 tool。
                if (ex & _WS_EX_TOOLWINDOW) and not (ex & _WS_EX_APPWINDOW):
                    return True
            found.append(hwnd)
        except Exception:
            pass
        return True

    proc = _WNDENUMPROC(cb)
    _alive_procs.append(proc)
    try:
        u.EnumWindows(proc, None)
    finally:
        try:
            _alive_procs.remove(proc)
        except ValueError:
            pass
    return found


def control_from_handle(hwnd):
    """句柄 → UIA 控件。失败返回 None（窗口可能在枚举和转换之间关掉了）"""
    try:
        return uia().ControlFromHandle(int(hwnd))
    except Exception:
        return None


# ---------- 4b. 找窗口：全程用 Win32 挑，只在最后把选中的那个转 UIA ----------
# 这一层是上面那条规矩的落实。**找窗口必须是纯 Win32 的**，只在确定"就是它"
# 之后才转 UIA 一次。
#
# 为什么不能"先全转成控件再挑"：转 UIA 会去激活对方的自动化接口，本机的
# 百度输入法注册了 115 个顶层窗口（还有 IME 类 171 个），逐个转过去能卡到
# 天荒地老。而按标题/进程号筛选，Win32 的 GetWindowTextW / GetClassNameW /
# GetWindowThreadProcessId 全是本地调用，635 个窗口扫完也就几毫秒。
#
# 顺带说一句：**标题不走 Win32**。GetWindowText 对别的进程的顶层窗口
# 勉强能用（读窗口自带的标题存储），但对别的进程里的**控件**是读不到的；
# 而 SendMessage(WM_GETTEXT) 会去敲对方的门 —— 对方不响应就卡住。
# 既然最终要跟 UIA 的 Name 对齐，标题就统一由 UIA 提供，只在最后转一次。

def window_facts(include_hidden=True, skip_tool=False, skip_junk=True):
    """纯 Win32 列出顶层窗口的基本信息。**全程不碰 UIA，毫秒级。**

    返回 [{handle, class, title, pid, visible, tool, rect}]。
    title 是 Win32 标题 —— 顶层窗口用 GetWindowTextW 读是可靠的（"读不到别的
    进程"那条限制针对的是**子控件**，不是顶层窗口）。不过它只是用来**筛**的，
    最终判断仍以 UIA 的 Name 为准，见 _scan_windows。

    skip_junk 默认开着：输入法浮窗、UWP 中转类这些直接排除在外。
    它们永远不含用户想操作的东西，而把 635 个顶层窗口逐个转 UIA 的代价
    高达几十秒 —— 本机百度输入法一家就注册了 115 个窗口。
    """
    _init_enum()
    u = ctypes.windll.user32
    out = []

    for h in top_handles(include_hidden=True, skip_tool=False):
        try:
            vis = bool(u.IsWindowVisible(ctypes.c_void_p(h)))
            ex = u.GetWindowLongW(ctypes.c_void_p(h), _GWL_EXSTYLE)
            tool = bool(ex & _WS_EX_TOOLWINDOW) and not bool(ex & _WS_EX_APPWINDOW)
            if not include_hidden and not vis:
                continue
            if skip_tool and tool:
                continue
            cb = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(ctypes.c_void_p(h), cb, 256)
            cls = cb.value or ""
            if skip_junk and (cls in _JUNK_CLASS or cls.startswith(_JUNK_PREFIX)):
                continue
            tb = ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(ctypes.c_void_p(h), tb, 512)
            pid = ctypes.c_uint(0)
            u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
            rc = wt.RECT()
            u.GetWindowRect(ctypes.c_void_p(h), ctypes.byref(rc))
            out.append({
                "handle": int(h),
                "class": cls,
                "title": (tb.value or "").strip(),
                "pid": pid.value,
                "visible": vis,
                "tool": tool,
                "rect": [rc.left, rc.top,
                         max(0, rc.right - rc.left), max(0, rc.bottom - rc.top)],
            })
        except Exception:
            continue
    return out


def top_controls(include_hidden=False, skip_tool=True):
    """顶层窗口控件列表。**只有这个函数才会真的去碰每一个窗口。**"""
    out = []
    for h in top_handles(include_hidden=include_hidden, skip_tool=skip_tool):
        c = control_from_handle(h)
        if c is not None:
            out.append(c)
    return out


def list_windows(include_hidden=False):
    """列出顶层窗口。返回 dict 列表，只保留有标题、有面积的"""
    out = []
    for w in top_controls(include_hidden=include_hidden):
        try:
            r = w.BoundingRectangle
            ww, hh = r.right - r.left, r.bottom - r.top
            title = (w.Name or "").strip()
            cls = getattr(w, "ClassName", "") or ""
            if ww <= 0 or hh <= 0:
                continue
            if not title and not include_hidden:
                continue
            if not include_hidden and (cls in _JUNK_CLASS
                                       or cls.startswith(_JUNK_PREFIX)):
                continue
            out.append({
                "handle": getattr(w, "NativeWindowHandle", 0),
                "title": title,
                "class": cls,
                "pid": getattr(w, "ProcessId", 0),
                "rect": [r.left, r.top, ww, hh],
                "center": [r.left + ww // 2, r.top + hh // 2],
                "minimized": bool(getattr(w, "IsMinimizePatternAvailable", False)
                                  and _is_minimized(w)),
            })
        except Exception:
            continue
    return out


def _is_minimized(win):
    try:
        return bool(win.GetWindowPattern().WindowVisualState == 2)
    except Exception:
        return False


def find_window(name=None, class_name=None, longest=False):
    """按标题（子串匹配）或类名找一个窗口。返回控件或 None

    两轮找：先在一眼看得见的真窗口里找；找不到再放宽到浮窗 / 隐藏窗口重来一遍。
    为什么要放宽：有些应用会把主窗口声明成 tool window，一次过滤就咬定
    「没有这个窗口」会让用户莫名其妙 —— 报"找不到"比报"找错了"更耽误事。

    标题只能用 UIA 读，所以这里先靠 Win32 把候选**排掉一大半**（不可见、浮窗、
    面积为零的），剩下的才逐个去问标题。本机 635 个顶层窗口里，第一轮筛完
    通常只剩十来个 —— 比"每个都转 UIA"快两个数量级。
    """
    got = _scan_windows(name, class_name, longest, relaxed=False)
    if got is not None:
        return got
    return _scan_windows(name, class_name, longest, relaxed=True)


def _scan_windows(name, class_name, longest, relaxed):
    """一轮搜索。**只把最终选中的那个转成 UIA 控件。**

    两级筛选：
      1. Win32 —— 可见性 / 是否浮窗 / 类名 / 面积 / 标题，全是本地调用。
         通常到这一步就只剩一两个候选。
      2. UIA —— 只对候选读 Name，作为最终裁决（UIA 的 Name 才是权威，
         Win32 标题只是用来筛的）。

    第 1 级筛完如果**一个都没命中**，还有一次兜底扫描，但它有预算
    （_UIA_SCAN_BUDGET）。不设预算的话，"找不到"会变成"卡几分钟"——
    这是真的踩过的坑：一个不存在的窗口，让一次搜索把所有顶层窗口
    逐个转了一遍 UIA。
    """
    cands = window_facts(include_hidden=relaxed, skip_tool=not relaxed)
    cands = [c for c in cands if c["rect"][2] > 0 and c["rect"][3] > 0]
    if class_name:
        cands = [c for c in cands if c["class"] == class_name]
    if not cands:
        return None

    if name:
        hits = [c for c in cands if name in c["title"]]
    elif class_name:
        hits = list(cands)
    else:
        hits = [c for c in cands if c["title"]]

    if longest:
        hits = sorted(hits, key=lambda c: -(c["rect"][2] * c["rect"][3]))

    if hits:
        ordered, cap = hits, len(hits)
    else:
        # Win32 标题没匹配上。可能 UIA 的 Name 和 Win32 标题不完全一样，
        # 也可能标题就是空的 —— 兜底扫一遍，但限定预算。
        ordered = sorted(cands, key=lambda c: -(c["rect"][2] * c["rect"][3]))
        cap = _UIA_SCAN_BUDGET

    for c in ordered[:cap]:
        w = control_from_handle(c["handle"])
        if w is None:
            continue
        try:
            t = (w.Name or "").strip()
            if name and name not in t:
                continue
            if not name and not class_name and not t:
                continue
            return w
        except Exception:
            continue
    return None


def find_window_by_pid(pid):
    """按进程号找顶层窗口。找不到返回 None

    **全程 Win32 筛选，最后只转一个。**
    按进程号匹配是纯本地调用（GetWindowThreadProcessId），可以把候选缩到
    一两个；转 UIA 只做一次。早先的写法是"把每个顶层窗口都转成控件再比进程号"，
    本机百度输入法注册了 115 个顶层窗口 —— 一次没命中就会卡到几分钟，
    表现得就像整个工具死住了。

    多轮放宽：可见真窗口 → 再加浮窗/隐藏窗口。有些应用主窗口是 tool window，
    一次就咬定"没这个窗口"，用户会莫名其妙。

    一个进程可能有多个顶层窗口（比如微信），取面积最大的那个 —— 那通常是主窗口。
    """
    if not pid:
        return None
    pid = int(pid)
    for include_hidden, skip_tool in ((False, True), (True, False)):
        hits = [c for c in window_facts(include_hidden=include_hidden,
                                       skip_tool=skip_tool)
                if c["pid"] == pid and c["rect"][2] > 0 and c["rect"][3] > 0]
        if not hits:
            continue
        hits.sort(key=lambda c: -(c["rect"][2] * c["rect"][3]))
        # 一个进程可能挂着几百个窗口（Chromium 就是这么干的），转换要有上限
        for c in hits[:_UIA_SCAN_BUDGET]:
            w = control_from_handle(c["handle"])
            if w is not None:
                return w
    return None


# UIA 里真正"能点"的控件类型
ACTIONABLE = ("ButtonControl", "EditControl", "MenuItemControl", "TabItemControl",
              "ListItemControl", "HyperlinkControl", "CheckBoxControl",
              "RadioButtonControl", "ComboBoxControl", "SplitButtonControl",
              "TreeItemControl", "DocumentControl", "TextControl")


def walk_controls(win, max_depth=6, limit=400):
    """把控件树压成 [{name, type, rect, center, depth}]

    只留可交互和有名字的节点。max_depth 默认 6 —— 再深基本是布局容器，
    对"找按钮"这件事没有帮助，反而把输出撑爆。
    """
    a = uia()
    out = []
    try:
        for c, d in a.WalkControl(win, maxDepth=max_depth):
            if len(out) >= limit:
                break
            try:
                r = c.BoundingRectangle
                ww, hh = r.right - r.left, r.bottom - r.top
                if ww <= 0 or hh <= 0:
                    continue
                tn = c.ControlTypeName or ""
                nm = (c.Name or "").strip()
                actionable = any(k in tn for k in ACTIONABLE)
                if not actionable and not nm:
                    continue
                if not actionable and tn in ("PaneControl", "GroupControl", "CustomControl"):
                    continue
                out.append({
                    "name": nm[:60],
                    "type": tn.replace("Control", ""),
                    "depth": d,
                    "rect": [r.left, r.top, ww, hh],
                    "center": [r.left + ww // 2, r.top + hh // 2],
                    "enabled": not bool(getattr(c, "IsEnabled", True) is False),
                })
            except Exception:
                continue
    except Exception:
        pass
    return out


def find_control(win, name=None, ctype=None, exact=False, max_depth=10):
    """在窗口内找控件（按名字子串 + 类型）。返回控件对象或 None

    优先返回面积最小的匹配项 —— 大容器常常也带同样的名字，小控件才是真按钮。
    """
    a = uia()
    best, best_area = None, None
    try:
        for c, _d in a.WalkControl(win, maxDepth=max_depth):
            try:
                nm = (c.Name or "").strip()
                tn = c.ControlTypeName or ""
                if name:
                    if exact and nm != name:
                        continue
                    if not exact and name not in nm:
                        continue
                if ctype and ctype not in tn:
                    continue
                r = c.BoundingRectangle
                ww, hh = r.right - r.left, r.bottom - r.top
                if ww <= 0 or hh <= 0:
                    continue
                area = ww * hh
                if best is None or area < best_area:
                    best, best_area = c, area
            except Exception:
                continue
    except Exception:
        pass
    return best


# ---------- 5. 截图 ----------

def grab_region(region=None):
    """截屏。region=(left, top, right, bottom)，None 表示整屏

    返回 PIL.Image（物理像素）。
    """
    from PIL import ImageGrab
    if region is None:
        return ImageGrab.grab(all_screens=True)
    return ImageGrab.grab(bbox=tuple(int(v) for v in region), all_screens=True)


# ---------- 6. 输出 ----------
# 技能是给模型读的，所以默认输出"对齐的纯文本"，比 JSON 省 token 也好读。

def emit(obj, as_json=False):
    import json
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    else:
        if isinstance(obj, str):
            print(obj)
        else:
            print(json.dumps(obj, ensure_ascii=False, indent=2))


def table(rows, headers):
    """把二维表打成对齐文本（按显示宽度算，中文按 2 格）"""
    def w(s):
        return sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(s))

    cols = len(headers)
    widths = [w(h) for h in headers]
    for r in rows:
        for i in range(cols):
            widths[i] = max(widths[i], w(r[i] if i < len(r) else ""))
    out = ["  ".join(h + " " * (widths[i] - w(h)) for i, h in enumerate(headers))]
    out.append("  ".join("-" * widths[i] for i in range(cols)))
    for r in rows:
        cells = []
        for i in range(cols):
            v = str(r[i] if i < len(r) else "")
            cells.append(v + " " * (widths[i] - w(v)))
        out.append("  ".join(cells))
    return "\n".join(out)


def die(msg, code=1):
    print("错误：" + msg, file=sys.stderr)
    sys.exit(code)
