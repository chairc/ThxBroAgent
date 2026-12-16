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

"""执行层：点、输、按、滚、拖、切、等、读

规矩（每个动作都走这一遍）：
  1. 先过 guard.py 的闸门。要确认的动作没有 --yes 就直接停，不点。
  2. 动手前留一张截图（出事能回看）。
  3. 做完写一条审计。
  4. 能验证的一定验证 —— 点完对比控件树看界面变了什么，输入完读回来。

定位优先用编号，不是坐标：
  python act.py click --ref 7 --window "某某软件"
  · 编号来自 map.py 的快照（map.py --window "…" --shot）
  · 动手前会按控件指纹把那个控件重新查一遍：查到就用它**现在**的位置，
    查不到就拒绝执行 —— 不会"差不多就在附近点一下"
  · 坐标（--at）只在你没有快照、或者要点的东西压根不是控件时才用

点击优先走语义接口：
  控件自己带的 Invoke / Select / Toggle / Expand 是"告诉它该干什么"，
  不用移动鼠标、不用抢前台、也不受窗口被挡住影响。
  只在控件不支持时才落到真实鼠标事件（那时会把光标位置存下来、点完放回去）。

用法示例：
  python act.py click --ref 7 --window "某某软件" --verify
  python act.py click --target "开始剪辑" --window "剪映专业版"
  python act.py click --at 625,1552
  python act.py type --text "你好，世界"
  python act.py key --press "ctrl+s"
  python act.py read --window "记事本"          # 读回来说了什么
  python act.py activate --window "记事本"
  python act.py wait --window "另存为"
"""

import argparse
import ctypes
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win      # noqa: E402
import guard     # noqa: E402
import map as refmap   # noqa: E402  别名带 ref 前缀：别让 import 遮蔽内置的 map()

OK, NEED_CONFIRM, DENIED, NOT_FOUND, ERR = 0, 2, 3, 4, 1
CHANGED = 5      # 目标窗口/控件在你看到的那个状态之后变过了，拒绝动手
STOPPED = 6      # 紧急停止生效中（stop.py on 之后）。只读动作（read/shot/wait）不受影响


def stop_active():
    """紧急停止是否生效。一个 STOP 标记文件就是全部机制：
    谁都能放（用户/上层 Agent/任何脚本），放了立刻生效，删掉立刻恢复。
    一次 CLI 调用 = 一个动作，所以入口查一次就够。"""
    return os.path.exists(os.path.join(guard.HOME, "STOP"))


# ---------- 光标保护 ----------
# 硬件点击必须移动光标 —— 这是 Win32 的机制，绕不过去。
# 但我们至少能把光标**放回原处**：用户手边的东西不该被我挪走。
# 真被挪走会怎样：用户正在别的窗口里选文本、拖滚动条，光标一跳就全废了。

class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _cursor_pos():
    p = _POINT()
    try:
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        return (p.x, p.y)
    except Exception:
        return None


def _restore_cursor(pos):
    if pos:
        try:
            ctypes.windll.user32.SetCursorPos(pos[0], pos[1])
        except Exception:
            pass


# ---------- 语义动作：能不动鼠标就不动 ----------
# 控件自己带的接口（Invoke / Select / Toggle / Expand）比"移动鼠标到它身上按一下"
# 干净得多：不移动光标、不抢前台、不受窗口被挡住影响、也不需要坐标是对的。
# 优先级顺序按"语义确定程度"排 —— Invoke 是"按下去"，最没有歧义。

_SEMANTIC = [
    ("Invoke", "GetInvokePattern", "Invoke",
     lambda p: p.Invoke(), "语义按下"),
    ("SelectionItem", "GetSelectionItemPattern", "Select",
     lambda p: p.Select(), "语义选中"),
    ("Toggle", "GetTogglePattern", "Toggle",
     lambda p: p.Toggle(), "语义切换"),
    ("ExpandCollapse", "GetExpandCollapsePattern", "Expand",
     lambda p: _expand(p), "语义展开"),
]


def _expand(p):
    """已经展开的就别再展开了 —— 再点一次反而把它收起来"""
    try:
        if p.ExpandCollapseState == 1:      # 1 = Expanded
            return
    except Exception:
        pass
    p.Expand()


def try_semantic(ctrl):
    """试着用语义接口操作控件。成功返回说明文字，做不到返回 None

    失败一律静默返回 None —— 调用方会降级到真实鼠标事件。
    这里不报错是因为"这个控件不支持语义动作"是完全正常的情况，
    不是异常：很多老程序、自绘控件、Chromium 里就只有一层壳。
    """
    for _label, getter, _meth, call, desc in _SEMANTIC:
        try:
            p = getattr(ctrl, getter)()
            if not p:
                continue
            call(p)
            return desc
        except Exception:
            continue
    return None


def live_control(win, uid, max_depth=12):
    """在当前树里按 uid 把控件找回来（控件对象 + 现在的位置）

    这就是 --ref 能安全用的原因：编号只用来"指认是哪一个"，
    真正动手前一定重新查一遍 —— 窗口滚过、列表变过、控件被重建过，
    快照里的坐标可能早就不是它了。查得到就用最新的位置，
    查不到就拒绝执行，绝不"差不多就在附近点一下"。
    """
    a = _win.uia()
    cache = {}
    try:
        for c, _d in a.WalkControl(win, maxDepth=max_depth):
            try:
                if refmap.uid_of(c, cache) == uid:
                    r = c.BoundingRectangle
                    if r.right - r.left <= 0 or r.bottom - r.top <= 0:
                        continue
                    return c, [r.left + (r.right - r.left) // 2,
                               r.top + (r.bottom - r.top) // 2]
            except Exception:
                continue
    except Exception:
        pass
    return None, None


def resolve_ref(args, win, ref=None):
    """编号 → (控件, 中心坐标, 条目, 提示语) 或 (None, None, None, 原因)

    ref 参数默认取 args.ref；--into-ref 这类"另一个编号"的场合可以单独传。
    """
    ref = args.ref if ref is None else ref
    key = refmap.window_key(win)
    entry, snap = refmap.find_ref(key, ref)
    if entry is None:
        if snap is None:
            return None, None, None, (
                "还没为「%s」存过快照。先跑一次：\n"
                "  python map.py --window \"%s\" --shot\n"
                "看一下有哪些编号，再回来点。" % (refmap.slug(win.Name or ""), (win.Name or "")[:20]))
        n = len(snap.get("items", []))
        return None, None, None, (
            "快照里没有 #%d 这个编号（有效范围是 #1 到 #%d）。\n"
            "  编号是**某一份快照**里的序号，不是控件的固定身份证 ——\n"
            "  窗口内容变过之后编号就会重排。重新跑一次 map.py 拿新编号：\n"
            "  python map.py --window \"%s\" --shot" % (ref, n, (win.Name or "")[:20]))

    c, center = live_control(win, entry["uid"])
    if c is None:
        return None, None, None, (
            "编号 #%d 当时是 %s「%s」，但**现在已经不在树里了**。\n"
            "  多半是这个控件被移走、隐藏或者整个界面重建过。\n"
            "  我没有在附近随便点一下 —— 那种「差不多」很容易点到别的按钮上。\n"
            "  重新跑一次 map.py 看看现在有什么：\n"
            "  python map.py --window \"%s\" --shot"
            % (ref, entry.get("type"), entry.get("name") or "-",
               (win.Name or "")[:20]))

    if snap.get("window", {}).get("rect") and win is not None:
        try:
            r = win.BoundingRectangle
            cur = [r.left, r.top, r.right - r.left, r.bottom - r.top]
            if cur != snap["window"]["rect"]:
                print("（提醒：窗口从 %s 挪到了 %s —— 已经按现在的位置重新算过了）"
                      % (snap["window"]["rect"], cur))
        except Exception:
            pass

    return c, center, entry, None


# ---------- 动作前后对比 ----------
# 现在的验证是"看前台标题变没变"，太弱：点了一个按钮，标题当然不变。
# 真正要回答的是「这一下到底生效了没有」——那就得看界面本身变了什么。

def snapshot_now(win, depth=12, limit=300):
    """抓一份当前的轻量快照，用来和动作前那份比"""
    try:
        return refmap.collect(win, depth=depth, limit=limit)
    except Exception:
        return []


def report_diff(before, after, title="这次动作的效果"):
    if not before or not after:
        return None
    changes = refmap.diff(before, after)
    return refmap.render_diff(changes) if changes else None


def _resolve_window(args):
    """把 --window / --pid 变成窗口控件；都没有就用前台

    按进程号时走 _win.find_window_by_pid，**不要**用
    GetRootControl().GetChildren() 自己遍历 —— 那个调用会被慢窗口拖死
    （实测 60 秒），而且还会静默少返回窗口。
    """
    a = _win.uia()
    if args.pid:
        return _win.find_window_by_pid(args.pid)
    if args.window:
        w = _win.find_window(name=args.window)
        if w is None:
            return None
        return w
    try:
        return a.GetForegroundControl()
    except Exception:
        return None


def _gate(action, target, args, win=None):
    """过闸门。返回 (是否继续, 退出码)

    --yes 是"用户已经点过头"的凭据：带上它，confirm 降级为放行；
    但 deny（黑名单程序 / readonly 模式）不降级 —— 那两类是硬墙。
    """
    app, exe = guard.app_of_window(
        pid=args.pid,
        title=(win.Name if win is not None else None))
    v = guard.verdict(action, target=target, app=app, exe=exe,
                      extra=getattr(args, "text", "") or "")

    yes = getattr(args, "yes", None)
    if v["decision"] == "confirm" and yes:
        print("（已带用户确认：「%s」）" % yes)
        return True, OK
    if v["decision"] == "allow":
        return True, OK

    label = {"confirm": "需要你确认", "deny": "被权限层拦住"}[v["decision"]]
    print("⛔ %s：%s" % (label, v["reason"]))
    print("   目标程序：%s%s" % (app, (" (%s)" % exe) if exe else ""))
    if v["decision"] == "confirm":
        print("   确认要做的话，带上 --yes \"用户同意的原话\" 再来一次。")
        return False, NEED_CONFIRM
    return False, DENIED


def _after(action, target, decision, extra=None):
    guard.audit(dict(action=action, target=str(target)[:120],
                     decision=decision, **(extra or {})))


# ---------- 各动作 ----------

def _verify_after(win, before, args, target, a):
    """动作之后核对两件事：界面变了什么 + 前台是不是预期的那个

    第一件才是重点。以前只比"前台标题含不含某个词"—— 点一个按钮标题当然不变，
    于是永远"验证不了"，等于没验证。现在拿控件树前后对比：
    多了什么、少了什么、哪个从灰变亮、哪个输入框长了字，一目了然。
    """
    code = OK
    if before and win is not None:
        txt = report_diff(before, snapshot_now(win))
        if txt:
            print("  核对：" + txt.replace("\n", "\n  "))
        else:
            print("  核对：界面没有任何变化。")
            print("    三种可能：没点中 / 效果不在这个窗口上 / 还没渲染出来")
            print("    （如果是慢界面，加大 --settle 再试）。")
            code = ERR
    try:
        fg = a.GetForegroundControl()
        now = (fg.Name or "").strip()
        if args.expect and args.expect not in now:
            print("  ⚠️ 预期前台含「%s」，实际是「%s」。" % (args.expect, now or "<无标题>"))
            code = ERR
    except Exception:
        pass
    return code


def do_click(args):
    win = _resolve_window(args)
    a = _win.uia()

    # 先过闸门再去找控件。
    # 顺序很重要：如果先找控件，"删除全部草稿"这种危险名字一旦没找到就直接返回
    # "找不到"，闸门根本没机会拦 —— 危险动作不该因为"没找到"而绕过检查。
    probe = args.target or args.at or ("#%d" % args.ref if args.ref else "")
    ok, code = _gate("click", probe, args, win)
    if not ok:
        _after("click", probe, "blocked")
        return code

    # ---- 定位：编号 > 坐标 / 名字 ----
    ctrl = None
    if args.ref:
        if win is None:
            # 找不到窗口是"没找到目标"（4），不是"出错"（1）——
            # 调用方靠退出码判断要不要重试 / 换写法，这两件事得分开。
            print("没找到窗口「%s」，而 --ref 必须知道是哪个窗口。"
                  % (args.window or ""))
            print("  先跑 python map.py 看现在屏幕上到底有哪些窗口 ——")
            print("  标题要能对上，注意别把括号/空格漏了。")
            _after("click", "#%d" % args.ref, "window-not-found")
            return NOT_FOUND
        ctrl, center, entry, why = resolve_ref(args, win)
        if ctrl is None:
            print(why)
            _after("click", "#%d" % args.ref, "ref-not-found")
            return NOT_FOUND
        x, y = center
        target = "#%d %s「%s」" % (args.ref, entry.get("type") or "?",
                                 entry.get("name") or "-")
    elif args.at:
        try:
            x, y = (int(v) for v in args.at.split(","))
        except Exception:
            _win.die("--at 格式应为 123,456")
        target = args.at
    else:
        if win is None:
            if args.window:
                print("没找到窗口「%s」。" % args.window)
                print("  先跑 python map.py 看现在屏幕上到底有哪些窗口。")
                return NOT_FOUND
            _win.die("没指定窗口，也拿不到前台窗口。用 --window 指定，或先 map.py 看看。")
        name = args.target
        if not name:
            _win.die("给 --ref 编号、--at 坐标、--target 控件名，三选一。")
        ctrl = _win.find_control(win, name=name, ctype=args.type)
        if ctrl is None:
            print("找不到名字含「%s」的控件。" % name)
            print("下一步：map.py --window \"%s\" --shot 看有哪些编号，"
                  "用 --ref 点比按名字找更准（同名控件不会歧义）。"
                  % (win.Name or "")[:20])
            return NOT_FOUND
        r = ctrl.BoundingRectangle
        x, y = r.left + (r.right - r.left) // 2, r.top + (r.bottom - r.top) // 2
        target = "%s@%d,%d" % (name, x, y)

    if args.dry_run:
        print("[演练] 会点 (%d,%d)，按键 %s。没有真的点。" % (x, y, args.button))
        _after("click", target, "dry-run")
        return OK

    # 动作前留一份控件树，动完拿它比"到底生效了没有"
    before = snapshot_now(win) if (args.verify and win is not None) else None

    # ---- 执行：能用语义接口就不用鼠标 ----
    sem = None
    if ctrl is not None and args.semantic != "off":
        sem = try_semantic(ctrl)

    shot = guard.shot("click")
    saved_cursor = None
    try:
        if sem:
            print("已操作 %s —— %s（没动鼠标、没抢前台）" % (target, sem))
        else:
            if ctrl is not None and args.semantic == "only":
                print("这个控件没有可用的语义接口，而你要求「只用语义动作」。")
                print("  想让它落到真实鼠标点击，去掉 --semantic only（默认就是 auto，"
                      "会自动降级）。")
                return NOT_FOUND
            saved_cursor = _cursor_pos()
            if win is not None and not args.at:
                win.SetActive()
                time.sleep(0.25)
            if args.button == "right":
                a.RightClick(x, y, waitTime=args.wait)
            elif args.button == "double":
                a.DoubleClick(x, y, waitTime=args.wait)
            else:
                a.Click(x, y, waitTime=args.wait)
            print("已点击 (%d,%d) → %s" % (x, y, target))
        time.sleep(args.settle)
    except Exception as e:
        print("点击失败：%r" % e)
        _after("click", target, "error", {"err": repr(e)})
        return ERR
    finally:
        # 光标放回原处 —— 用户手边的东西不能被我挪走
        if saved_cursor:
            _restore_cursor(saved_cursor)

    if shot:
        print("  动作前截图：%s" % shot)

    final = OK
    if args.verify:
        final = _verify_after(win, before, args, target, a)
    _after("click", target, "executed" if final == OK else "verify-fail",
           {"shot": shot, "semantic": sem})
    return final


def do_type(args):
    win = _resolve_window(args)
    a = _win.uia()
    text = args.text

    # --into-ref N / --into 名字：把键盘焦点交给那个框。
    # 先试 SetFocus —— 那是"直接告诉它你来接收键盘"，不碰鼠标；
    # 不支持才退回点击，而且点完把光标放回原处。
    #
    # 优先编号而不是名字：输入框的"名字"往往就是它里面的内容，
    # 敲完一次字名字就变了，按名字找第二次必然落空。
    focus = None
    if args.into_ref:
        # 注意这里**不能**写成 `if args.into_ref and win is not None` ——
        # 那样窗口找不到时会静悄悄跳过指定焦点这一步，然后把字打到
        # "当前碰巧有焦点的地方"。用户以为填进了 A 框，实际可能填进了 B 框，
        # 而且不会报错。这种静默错位比直接报错危险得多。
        if win is None:
            print("没找到窗口「%s」，而 --into-ref 必须知道是哪个窗口。"
                  % (args.window or ""))
            print("  先跑 python map.py 看看现在有哪些编号。")
            _after("type", "#%d" % args.into_ref, "window-not-found")
            return NOT_FOUND
        c, _center, entry, why = resolve_ref(args, win, ref=args.into_ref)
        if c is None:
            print(why)
            _after("type", "#%d" % args.into_ref, "ref-not-found")
            return NOT_FOUND
        focus = ("#%d %s「%s」" % (args.into_ref, entry.get("type") or "?",
                                entry.get("name") or "-"), c)
    elif args.into and win is not None:
        c = _win.find_control(win, name=args.into, ctype=None)
        if c is not None:
            focus = ("「%s」" % args.into, c)

    if focus is not None:
        label, c = focus
        try:
            c.SetFocus()
            time.sleep(0.25)
        except Exception:
            saved = _cursor_pos()
            try:
                c.Click(waitTime=0.05)
            finally:
                _restore_cursor(saved)
            time.sleep(0.25)
        print("键盘焦点已交给 %s" % label)

    ok, code = _gate("type", text[:60], args, win)
    if not ok:
        _after("type", text[:60], "blocked")
        return code

    if args.dry_run:
        print("[演练] 会输入 %d 个字：「%s」。没有真的输入。"
              % (len(text), text[:40]))
        _after("type", text[:60], "dry-run")
        return OK

    shot = guard.shot("type")
    method = "逐字敲" if args.keystrokes else "剪贴板粘贴"

    # 剪贴板是用户的东西，不是我们的草稿纸：动手前先备份，用完还回去。
    # 不还的话，用户刚复制的那段东西就没了 —— 这种损失很小，但很烦人，
    # 而且用户根本想不到是自动化脚本干的。
    old_clip = None if args.keystrokes else _win.clip_get()

    try:
        if args.keystrokes:
            a.SendKeys(text, waitTime=0.01)
        else:
            if not _win.clip_set(text):
                print("写剪贴板失败（可能被别的程序占着）。改用 --keystrokes 逐字敲。")
                _after("type", text[:60], "error", {"err": "clip_set failed"})
                return ERR
            time.sleep(0.2)
            if win is not None:
                win.SetActive()
                time.sleep(0.2)
            a.SendKeys("{Ctrl}v", waitTime=0.05)
        time.sleep(args.settle)
    except Exception as e:
        print("输入失败：%r" % e)
        _after("type", text[:60], "error", {"err": repr(e)})
        return ERR
    finally:
        if old_clip is not None:
            _win.clip_set(old_clip)

    print("已输入（%s）%d 个字" % (method, len(text)))
    if shot:
        print("  动作前截图：%s" % shot)

    # 输入类动作一定要回读 —— 不然你不知道字有没有真的进去。
    # 有 --into-ref 时直接读那个框自己的 Value，比"窗口里第一个文本控件"
    # 准得多：窗口里可能有搜索框、地址栏好几个能读的地方。
    if args.verify and win is not None:
        got = None
        if focus is not None:
            try:
                got = focus[1].GetValuePattern().Value
            except Exception:
                got = None
        if got is None:
            got = _read_text(win)
        if got is None:
            print("  核对：这个控件读不回来，没法自动验证 —— 请用截图确认。")
        else:
            hit = text.strip() and text.strip() in got
            print("  核对：%s（控件里现有 %d 个字）"
                  % ("✅ 内容已进去" if hit else "⚠️ 没读到刚输入的内容", len(got)))
            if not hit:
                _after("type", text[:60], "verify-fail", {"len": len(got)})
                return ERR

    _after("type", text[:60], "executed", {"shot": shot, "len": len(text)})
    return OK


def _read_text(win):
    """把窗口里第一个可读文本控件的内容读出来"""
    a = _win.uia()
    try:
        for c, _d in a.WalkControl(win, maxDepth=10):
            try:
                tn = c.ControlTypeName or ""
                if "Document" in tn or "Edit" in tn or "Text" in tn:
                    v = c.GetValuePattern().Value
                    if v is not None:
                        return v
            except Exception:
                continue
    except Exception:
        pass
    return None


# ---------- 按键：直接发 Win32 键盘事件 ----------
# 不走 SendKeys 的字符串语法 —— 那套语法要转义 { } + ^ % ~，一漏就按错键。
# 直接按虚拟键码发，可控也可预测。

_VK_MOD = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10,
           "win": 0x5B, "super": 0x5B, "cmd": 0x5B}
_VK_NAMED = {
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "space": 0x20, "backspace": 0x08, "back": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22, "capslock": 0x14,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "pause": 0x13,
}
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_EXTENDED = 0x0001
# 这些键要带 extended 标志，否则小键盘/方向键行为会不对
_EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22, 0x2D, 0x2E,
             0x5B, 0x5C, 0x0D}


def vk_of(key):
    """把一个键名转成虚拟键码。不认识就返回 None"""
    k = key.strip().lower()
    if k in _VK_NAMED:
        return _VK_NAMED[k]
    if k in _VK_MOD:
        return _VK_MOD[k]
    if len(k) == 1:
        c = k.upper()
        if "A" <= c <= "Z" or "0" <= c <= "9":
            return ord(c)
    if k.startswith("f") and k[1:].isdigit() and 1 <= int(k[1:]) <= 24:
        return 0x70 + int(k[1:]) - 1
    return None


def press_combo(combo, hold=0.05):
    """按一个组合键，如 "ctrl+s"、"alt+f4"、"enter"、"ctrl+shift+z"
    """
    parts = [p for p in combo.replace(" ", "").split("+") if p]
    if not parts:
        return False, "组合键是空的"
    mods = [p for p in parts[:-1] if p.lower() in _VK_MOD]
    main = parts[-1]
    unknown = [p for p in parts[:-1] if p.lower() not in _VK_MOD]
    if unknown:
        return False, "不认识修饰键：%s" % "、".join(unknown)

    vk_main = vk_of(main)
    if vk_main is None:
        return False, "不认识的键：%s" % main

    u = __import__("ctypes").windll.user32
    down, up = [], []

    def send(vk, is_up):
        flags = _KEYEVENTF_KEYUP if is_up else 0
        if vk in _EXTENDED:
            flags |= _KEYEVENTF_EXTENDED
        u.keybd_event(vk, 0, flags, 0)

    try:
        for m in mods:
            vk = _VK_MOD[m.lower()]
            send(vk, False)
            down.append(vk)
        send(vk_main, False)
        time.sleep(hold)
        send(vk_main, True)
        for vk in reversed(down):
            send(vk, True)
        return True, None
    except Exception as e:
        # 中途异常也要把按下的键抬起来，否则会卡住修饰键
        for vk in reversed(down):
            try:
                send(vk, True)
            except Exception:
                pass
        return False, repr(e)


def do_key(args):
    win = _resolve_window(args)
    combo = args.press
    # 组合键本身也过闸门：Ctrl+S 会覆盖文件，Alt+F4 会关窗口
    ok, code = _gate("key", combo, args, win)
    if not ok:
        _after("key", combo, "blocked")
        return code

    if args.dry_run:
        print("[演练] 会按 %s。没有真的按。" % combo)
        _after("key", combo, "dry-run")
        return OK

    shot = guard.shot("key")
    try:
        if win is not None:
            win.SetActive()
            time.sleep(0.25)
    except Exception:
        pass

    done, err = press_combo(combo)
    if not done:
        print("按键失败：%s" % err)
        _after("key", combo, "error", {"err": err})
        return ERR
    time.sleep(args.settle)
    print("已按键 %s" % combo)
    if shot:
        print("  动作前截图：%s" % shot)
    _after("key", combo, "executed", {"shot": shot})
    return OK


def do_scroll(args):
    a = _win.uia()
    if args.at:
        x, y = (int(v) for v in args.at.split(","))
    else:
        _win.setup_dpi()
        x, y = _win.screen_size()[0] // 2, _win.screen_size()[1] // 2
    ok, code = _gate("scroll", "scroll@%d,%d dy=%d" % (x, y, args.dy), args)
    if not ok:
        _after("scroll", "dy=%d" % args.dy, "blocked")
        return code
    if args.dry_run:
        print("[演练] 会在 (%d,%d) 滚 %d。没有真的滚。" % (x, y, args.dy))
        return OK
    saved = _cursor_pos()
    try:
        a.SetCursorPos(x, y)
        time.sleep(0.15)
        a.WheelDown(wheelTimes=abs(args.dy) // 120 if args.dy < 0 else 0)
        a.WheelUp(wheelTimes=args.dy // 120 if args.dy > 0 else 0)
        time.sleep(args.settle)
    except Exception as e:
        print("滚动失败：%r" % e)
        return ERR
    finally:
        _restore_cursor(saved)
    print("已在 (%d,%d) 滚动 %d" % (x, y, args.dy))
    _after("scroll", "dy=%d" % args.dy, "executed")
    return OK


def do_drag(args):
    a = _win.uia()
    try:
        x1, y1 = (int(v) for v in args.src.split(","))
        x2, y2 = (int(v) for v in args.dst.split(","))
    except Exception:
        _win.die("--from / --to 格式应为 123,456")
    ok, code = _gate("drag", "drag %d,%d→%d,%d" % (x1, y1, x2, y2), args)
    if not ok:
        _after("drag", "%d,%d→%d,%d" % (x1, y1, x2, y2), "blocked")
        return code
    if args.dry_run:
        print("[演练] 会从 (%d,%d) 拖到 (%d,%d)。没有真的拖。" % (x1, y1, x2, y2))
        return OK
    shot = guard.shot("drag")
    saved = _cursor_pos()
    u = ctypes.windll.user32
    try:
        a.SetCursorPos(x1, y1)
        time.sleep(0.2)
        # 用 Win32 鼠标事件做按下-移动-松开，uiautomation 没有现成的拖拽
        u.mouse_event(0x0002, 0, 0, 0, 0)              # LEFTDOWN
        try:
            steps = 12
            for i in range(1, steps + 1):
                a.SetCursorPos(x1 + (x2 - x1) * i // steps,
                               y1 + (y2 - y1) * i // steps)
                time.sleep(0.03)
        finally:
            # 松开必须放在 finally：中途出错时如果没抬手，
            # 整个系统会一直以为左键按着 —— 用户之后点哪儿都在拖框选。
            u.mouse_event(0x0004, 0, 0, 0, 0)          # LEFTUP
        time.sleep(args.settle)
    except Exception as e:
        print("拖拽失败：%r" % e)
        _after("drag", "err", "error", {"err": repr(e)})
        return ERR
    finally:
        _restore_cursor(saved)
    print("已拖拽 (%d,%d) → (%d,%d)" % (x1, y1, x2, y2))
    if shot:
        print("  动作前截图：%s" % shot)
    _after("drag", "%d,%d→%d,%d" % (x1, y1, x2, y2), "executed", {"shot": shot})
    return OK


def do_activate(args):
    win = _resolve_window(args)
    if win is None:
        print("没找到窗口「%s」。" % (args.window or ""))
        return NOT_FOUND
    if args.dry_run:
        print("[演练] 会把「%s」切到前台。" % (win.Name or ""))
        return OK
    try:
        win.SetActive()
        time.sleep(args.settle)
        fg = _win.uia().GetForegroundControl()
        print("已切到前台：「%s」" % (fg.Name or ""))
    except Exception as e:
        print("切换失败：%r" % e)
        return ERR
    _after("activate", win.Name or "", "executed")
    return OK


def do_wait(args):
    if args.seconds:
        time.sleep(args.seconds)
        print("已等待 %.1f 秒" % args.seconds)
        _after("wait", "seconds=%.1f" % args.seconds, "executed")
        return OK
    if args.window:
        deadline = time.time() + args.timeout
        while time.time() < deadline:
            if _win.find_window(name=args.window) is not None:
                print("「%s」已出现" % args.window)
                return OK
            time.sleep(0.4)
        print("等了 %.0f 秒，「%s」还没出现。" % (args.timeout, args.window))
        _after("wait", args.window, "timeout")
        return NOT_FOUND
    _win.die("要给 --seconds 或 --window 之一")


def do_read(args):
    win = _resolve_window(args)
    if win is None:
        print("没找到窗口。")
        return NOT_FOUND
    if args.find:
        c = _win.find_control(win, name=args.find)
        if c is None:
            print("找不到含「%s」的控件。" % args.find)
            return NOT_FOUND
        try:
            v = c.GetValuePattern().Value
        except Exception:
            v = None
        if v is None:
            try:
                v = c.Name
            except Exception:
                v = None
        print(v if v else "（这个控件没有可读内容）")
        return OK
    v = _read_text(win)
    if v is None:
        print("这个窗口读不出文本。若是 Qt / 浏览器界面，改用 look.py --shot --grid 看图。")
        return NOT_FOUND
    print(v)
    return OK


def do_shot(args):
    _win.setup_dpi()
    import look
    if args.region:
        x, y, w, h = (int(v) for v in args.region.split(","))
        img = _win.grab_region((x, y, x + w, y + h))
        origin = (x, y)
    elif args.window:
        w = _win.find_window(name=args.window)
        if w is None:
            print("没找到窗口。")
            return NOT_FOUND
        r = w.BoundingRectangle
        img = _win.grab_region((r.left, r.top, r.right, r.bottom))
        origin = (r.left, r.top)
    else:
        img = _win.grab_region(None)
        origin = (0, 0)
    if args.grid:
        img = look.annotate_grid(img, args.grid, origin=origin)
    p = look.save_shot(img, args.window or "screen")
    print(p)
    return OK


# ---------- 入口 ----------

def build_parser():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · 做（执行层）")
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--window", help="目标窗口标题片段")
        p.add_argument("--pid", type=int, help="目标进程号")
        p.add_argument("--yes", metavar="REASON",
                       help="危险动作的确认语。只有用户明确同意后才该带这个参数")
        p.add_argument("--dry-run", action="store_true", help="只演练，不真做")
        p.add_argument("--settle", type=float, default=0.5,
                       help="动作后等多久再继续（秒），默认 0.5")
        p.add_argument("--wait", type=float, default=0.1, help="每个输入事件间隔")

    p = sub.add_parser("click", help="点一下")
    common(p)
    p.add_argument("--ref", type=int, metavar="N",
                   help="按 map.py 报的编号点（推荐）。执行前会按控件指纹复查一遍，"
                        "控件没了就拒绝，不会点到别的地方去")
    p.add_argument("--at", help="屏幕坐标 X,Y（look.py 网格上读的数）")
    p.add_argument("--target", help="按控件名找，找到就点它的中心")
    p.add_argument("--type", dest="type", help="配合 --target 限定控件类型，如 Button")
    p.add_argument("--button", choices=["left", "right", "double"], default="left")
    p.add_argument("--semantic", choices=["auto", "only", "off"], default="auto",
                   help="语义动作用不用：auto=优先用、不行就落到鼠标（默认）；"
                        "only=只用语义、不支持就报错；off=直接鼠标点")
    p.add_argument("--verify", action="store_true",
                   help="点完对比控件树，回报界面具体变了什么")
    p.add_argument("--expect", help="配合 --verify：期望前台标题含什么")

    p = sub.add_parser("type", help="输入文字")
    common(p)
    p.add_argument("--text", required=True, help="要输入的内容")
    p.add_argument("--into", help="先点一下名字含这个的控件，再输入")
    p.add_argument("--into-ref", type=int, metavar="N",
                   help="按 map.py 的编号把键盘焦点交给那个控件（比 --into 按名字稳："
                        "输入框的『名字』常常就是它里面的内容，敲一次字名字就变了）")
    p.add_argument("--keystrokes", action="store_true", help="逐字敲（不用剪贴板）")
    p.add_argument("--verify", action="store_true", help="输入完读回来核对")

    p = sub.add_parser("key", help="按组合键")
    common(p)
    p.add_argument("--press", required=True, help="如 ctrl+s / enter / esc / alt+f4")

    p = sub.add_parser("scroll", help="滚轮")
    common(p)
    p.add_argument("--at", help="在哪个位置滚 X,Y")
    p.add_argument("--dy", type=int, required=True, help="正数向上，负数向下；一格=120")

    p = sub.add_parser("drag", help="拖拽")
    common(p)
    p.add_argument("--from", dest="src", required=True, help="起点 X,Y")
    p.add_argument("--to", dest="dst", required=True, help="终点 X,Y")

    p = sub.add_parser("activate", help="把窗口切到前台")
    common(p)

    p = sub.add_parser("wait", help="等时间 / 等窗口出现")
    common(p)
    p.add_argument("--seconds", type=float)
    p.add_argument("--timeout", type=float, default=15)

    p = sub.add_parser("read", help="读窗口里的文字（用来验证）")
    common(p)
    p.add_argument("--find", help="读名字含这个的控件")

    p = sub.add_parser("shot", help="截一张图")
    common(p)
    p.add_argument("--region", metavar="X,Y,W,H")
    p.add_argument("--grid", type=int, nargs="?", const=200, default=0)

    return ap


HANDLERS = {"click": do_click, "type": do_type, "key": do_key, "scroll": do_scroll,
            "drag": do_drag, "activate": do_activate, "wait": do_wait,
            "read": do_read, "shot": do_shot}


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        print("\n常用：click --at X,Y / type --text \"…\" / read --window \"…\"")
        return
    if stop_active() and args.cmd not in ("read", "shot", "wait"):
        print("⛔ 紧急停止生效中 —— 这个动作没有执行。")
        print("   （只读的 read / shot / wait 不受影响。恢复：python stop.py off）")
        sys.exit(STOPPED)
    _win.setup_dpi()

    code = HANDLERS[args.cmd](args)
    sys.exit(code or OK)


if __name__ == "__main__":
    main()
