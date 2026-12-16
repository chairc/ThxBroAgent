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

"""自检靶子：一个完全属于本技能自己的小窗口

为什么不用记事本当靶子（我们真的踩过）：
  新版记事本是「单进程多标签」。你以为是"开一个临时记事本"，
  其实是在用户**已有的那个记事本进程**里多开了一个标签页。
  收尾时一句 taskkill /IM notepad.exe，会连用户没保存的文档一起杀掉 ——
  实测一次性干掉了 8 个标签页（其中 3 个标着「已修改」）。
  那次侥幸被记事本的会话恢复兜住了，但那是运气，不是设计。

  自检工具的第一条纪律是「自己绝对不能出事故」。
  拿别的程序当靶子，就是在拿用户的数据当耗材。所以靶子必须满足三条：
    · 自己起的独立进程 —— 关它不碰任何别的东西
    · 里面没有任何用户数据 —— 挂了也无损
    · 控件种类齐全 —— 覆盖普通/禁用/可勾选/可输入/可展开/可选中

  纯 ctypes 建原生 Win32 控件：零第三方依赖（不用 tkinter，很多 Python
  发行版没编进去），任何 Python 都能跑；而且原生控件的 UIA 支持最好，
  正好是要测的场景。

用法：
  python _target.py               起一个靶子，留着（自己点「退出靶子」关）
  python _target.py --auto 25     25 秒后自己退出（自检用，防挂死）
  python _target.py --moved       标题带「已变」，测 diff 能不能看出标题变化
  python _target.py --tag abc123  标题带上这个后缀，好让调用方精确认出自己那一只

  ↑ 最后那个别省：自检要"只认自己起的这只靶子"。按进程号认是不行的 ——
    venv 里的 python.exe 是个跳板，会再拉一个真解释器当子进程，
    Popen 拿到的 pid 和窗口真正的 pid 不是一回事（实测踩过）。
    所以在标题里放一个随机短串，按它去认，最稳。

窗口里每个控件的用途：
  状态标签   一开始是「靶子就绪」，任何按钮生效都会改它 —— 这是"动作生效了吗"的答案
  普通按钮   Invoke  —— 点了状态标签会变
  切换我     点了把窗口标题改成「DOP 自检靶子（已变）」
  禁用按钮   永远是灰的 —— 测 enabled 状态能不能被读出来
  点我计数   每点一次状态标签变成「点过 N 次」—— 测值变化
  勾选项     Toggle
  输入框     Value（能读回，替代记事本正文）
  下拉框     ExpandCollapse
  列表框     SelectionItem
  退出靶子   关掉自己
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import sys

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

# ---------- 64 位句柄安全 ----------
# CreateWindowExW 不声明 restype 的话，Python 默认按 c_int 收返回值，
# 64 位下句柄会被截掉一半 —— 表现是 setfont/操作全失败，甚至崩。
# 这里的每个函数都要把参数和返回类型写全。
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, ctypes.c_uint,
                             wt.WPARAM, wt.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", ctypes.c_uint),
                ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE),
                ("hIcon", wt.HICON),
                # wintypes 里没有 HCURSOR（HANDLE 家族没收它），用通用 HANDLE
                ("hCursor", wt.HANDLE),
                ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [
    ctypes.c_uint, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_uint,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.RegisterClassW.restype = ctypes.c_ushort
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wt.HWND, ctypes.c_uint,
                                  wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = LRESULT
user32.SendMessageW.argtypes = [wt.HWND, ctypes.c_uint,
                                wt.WPARAM, wt.LPARAM]
user32.SetWindowTextW.restype = wt.BOOL
user32.SetWindowTextW.argtypes = [wt.HWND, wt.LPCWSTR]
user32.EnableWindow.restype = wt.BOOL
user32.EnableWindow.argtypes = [wt.HWND, wt.BOOL]
user32.DestroyWindow.restype = wt.BOOL
user32.DestroyWindow.argtypes = [wt.HWND]
user32.ShowWindow.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.LoadCursorW.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_void_p
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.c_uint,
                            ctypes.c_void_p]
user32.KillTimer.restype = wt.BOOL
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_void_p]
user32.GetMessageW.restype = ctypes.c_int
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND,
                               ctypes.c_uint, ctypes.c_uint]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
gdi32.GetStockObject.restype = wt.HGDIOBJ
gdi32.GetStockObject.argtypes = [ctypes.c_int]

# ---------- 常量 ----------
WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_VISIBLE = 0x10000000
WS_CHILD = 0x40000000
WS_BORDER = 0x00800000
WS_TABSTOP = 0x00010000
WS_VSCROLL = 0x00200000
ES_AUTOHSCROLL = 0x0080
CBS_DROPDOWNLIST = 0x0003
CBS_HASSTRINGS = 0x0200
LBS_NOTIFY = 0x0001
LBS_HASSTRINGS = 0x0040
BS_AUTOCHECKBOX = 0x0003
BS_PUSHBUTTON = 0x00000000

WM_SETFONT = 0x0030
WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_TIMER = 0x0113

CB_ADDSTRING = 0x0143
CB_SETCURSEL = 0x014E
LB_ADDSTRING = 0x0180

ID_STATUS = 1100
ID_PLAIN = 1001
ID_RETITLE = 1002
ID_DISABLED = 1003
ID_COUNT = 1004
ID_CHECK = 1005
ID_EDIT = 1006
ID_COMBO = 1007
ID_LIST = 1008
ID_QUIT = 1009

TITLE_BASE = "DOP 自检靶子"
TIMER_ID = 7
DEFAULT_GUI_FONT = 17
COLOR_WINDOW_BRUSH = 6          # COLOR_WINDOW + 1
IDC_ARROW = 32512

S = {"count": 0, "status": None, "proc": None, "auto": 0, "tag": ""}


def _title(moved=False):
    """窗口标题。--tag 的后缀一直保留 —— 调用方是靠它认自己那一只的，
    中途换标题时把它弄丢，调用方就再也找不到这只靶子了。"""
    t = TITLE_BASE + (" " + S["tag"] if S["tag"] else "")
    return t + ("（已变）" if moved else "")


def _ptr(obj):
    """把 ctypes 句柄转成整数，喂给 WPARAM / LPARAM"""
    if obj is None:
        return 0
    try:
        return ctypes.cast(obj, ctypes.c_void_p).value or 0
    except Exception:
        return 0


def _send_str(hwnd, msg, text, wparam=0):
    """给控件发带字符串的消息（ComboBox/ListBox 加项都走这条路）

    必须自己拿住 c_wchar_p 的引用：cast 完立刻取地址、临时对象被 GC 的话，
    传过去的就是个野指针 —— 表现是高概率崩溃或者加进去一串乱码。
    """
    buf = ctypes.c_wchar_p(text)
    addr = ctypes.cast(buf, ctypes.c_void_p).value
    return user32.SendMessageW(hwnd, msg, wt.WPARAM(wparam), wt.LPARAM(addr))


def _wndproc(hwnd, msg, wparam, lparam):
    if msg == WM_COMMAND:
        cid = wparam & 0xFFFF
        if cid == ID_PLAIN:
            _set_status("普通按钮被点了")
        elif cid == ID_RETITLE:
            user32.SetWindowTextW(hwnd, _title(moved=True))
            _set_status("标题已改成「已变」")
        elif cid == ID_COUNT:
            S["count"] += 1
            _set_status("点过 %d 次" % S["count"])
        elif cid == ID_CHECK:
            _set_status("勾选项被切换了")
        elif cid == ID_QUIT:
            user32.DestroyWindow(hwnd)
        return 0
    if msg == WM_TIMER:
        if S["auto"]:
            user32.KillTimer(hwnd, TIMER_ID)
            user32.DestroyWindow(hwnd)
        return 0
    if msg == WM_CLOSE:
        user32.DestroyWindow(hwnd)
        return 0
    if msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _set_status(text):
    if S["status"]:
        user32.SetWindowTextW(S["status"], text)


def main():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · 自检靶子")
    ap.add_argument("--auto", type=float, default=0,
                    help="多少秒后自己退出（自检用，免得起完挂着不走）")
    ap.add_argument("--moved", action="store_true",
                    help="标题直接带「已变」，测 diff 看得出标题变化")
    ap.add_argument("--tag", default="",
                    help="标题后缀，让调用方精确认出自己起的那一只")
    args = ap.parse_args()

    # 跟 _win 一样设成 DPI 感知，否则坐标系不一致，点击会偏
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    hinst = kernel32.GetModuleHandleW(None)
    cls_name = "DOPTargetWnd"
    S["proc"] = WNDPROC(_wndproc)
    S["tag"] = (args.tag or "").strip()

    wc = WNDCLASSW()
    wc.style = 0
    wc.lpfnWndProc = ctypes.cast(S["proc"], ctypes.c_void_p)
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = hinst
    wc.hIcon = None
    wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
    wc.hbrBackground = ctypes.cast(COLOR_WINDOW_BRUSH, wt.HBRUSH)
    wc.lpszMenuName = None
    wc.lpszClassName = cls_name

    if not user32.RegisterClassW(ctypes.byref(wc)):
        err = kernel32.GetLastError()
        if err != 1410:             # 1410 = 类已注册（同一进程里跑第二次）
            raise ctypes.WinError(err)

    title = _title(args.moved)
    hwnd = user32.CreateWindowExW(
        0, cls_name, title, WS_OVERLAPPEDWINDOW | WS_VISIBLE,
        140, 140, 520, 420, None, None, hinst, None)
    if not hwnd:
        raise ctypes.WinError(kernel32.GetLastError())

    font = gdi32.GetStockObject(DEFAULT_GUI_FONT)

    def ctl(text, cls, style, x, y, w, h, cid=0):
        # 参数顺序是「文字, 类名, ...」—— 和这里所有调用点一致。
        # 别小看这个顺序：写反过一次（定义成 cls 在前、调用成 text 在前），
        # 结果那句中文被当成窗口类名，CreateWindowExW 报 1407「找不到窗口类」，
        # 而窗口本身照样弹出来、里面空的 —— 现象长得像"UIA 读不到控件"，
        # 能让人往完全错误的方向查半天。
        c = user32.CreateWindowExW(
            0, cls, text, WS_CHILD | WS_VISIBLE | style,
            x, y, w, h, hwnd, wt.HMENU(cid), None, None)
        # CreateWindowExW 失败只返回 NULL，不抛异常，必须自己查。
        if not c:
            raise ctypes.WinError(kernel32.GetLastError())
        if font:
            user32.SendMessageW(c, WM_SETFONT, wt.WPARAM(_ptr(font)),
                                wt.LPARAM(1))
        return c

    S["status"] = ctl("靶子就绪（还没点过任何东西）", "STATIC", 0,
                      20, 12, 460, 24, ID_STATUS)

    ctl("普通按钮", "BUTTON", BS_PUSHBUTTON | WS_TABSTOP, 20, 48, 130, 34, ID_PLAIN)
    ctl("切换我", "BUTTON", BS_PUSHBUTTON | WS_TABSTOP, 164, 48, 130, 34, ID_RETITLE)
    dis = ctl("禁用按钮", "BUTTON", BS_PUSHBUTTON, 308, 48, 130, 34, ID_DISABLED)
    user32.EnableWindow(dis, False)

    ctl("点我计数", "BUTTON", BS_PUSHBUTTON | WS_TABSTOP, 20, 94, 130, 34, ID_COUNT)
    ctl("勾选项", "BUTTON", BS_AUTOCHECKBOX | WS_TABSTOP, 164, 99, 130, 24, ID_CHECK)

    ed = ctl("", "EDIT", ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP,
             20, 142, 300, 28, ID_EDIT)
    user32.SetWindowTextW(ed, "在这里打字")

    cb = ctl("", "COMBOBOX",
             CBS_DROPDOWNLIST | CBS_HASSTRINGS | WS_TABSTOP | WS_VSCROLL,
             20, 182, 200, 200, ID_COMBO)
    for s in ("第一项", "第二项", "第三项"):
        _send_str(cb, CB_ADDSTRING, s)
    user32.SendMessageW(cb, CB_SETCURSEL, wt.WPARAM(0), wt.LPARAM(0))

    lb = ctl("", "LISTBOX",
             LBS_NOTIFY | LBS_HASSTRINGS | WS_BORDER | WS_TABSTOP,
             20, 226, 200, 96, ID_LIST)
    for s in ("列表第一项", "列表第二项", "列表第三项"):
        _send_str(lb, LB_ADDSTRING, s)

    ctl("退出靶子", "BUTTON", BS_PUSHBUTTON | WS_TABSTOP, 340, 286, 130, 34, ID_QUIT)

    if args.auto > 0:
        S["auto"] = int(args.auto * 1000)
        user32.SetTimer(hwnd, ctypes.c_void_p(TIMER_ID), S["auto"], None)

    user32.ShowWindow(hwnd, 5)          # SW_SHOW
    user32.UpdateWindow(hwnd)
    print("靶子窗口已就绪：pid=%d hwnd=%s 标题=%s"
          % (kernel32.GetCurrentProcessId(), hwnd, title))
    sys.stdout.flush()

    msg = wt.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
