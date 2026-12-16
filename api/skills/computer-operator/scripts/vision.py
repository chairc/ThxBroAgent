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

"""视觉层：给"控件树读不到"的界面（Qt 自绘 / 游戏 / canvas）一套编号操作闭环。

和桌面层（map.py/act.py）同一套哲学，只是感知从 UIA 换成 OCR：

    map    截窗口 → OCR 识别文字块 → 编号 #N + 带编号框截图 + 清单
    click  按 #N 点。执行前重新 OCR 复查（按 文字+就近位置 复查指纹），
           对不上拒绝；点击走真实鼠标（这类界面没有语义接口可降级），
           光标保护、过 guard 闸门、点完 OCR diff 核对变了什么。

诚实边界（先认清再用）：
- OCR 只看得到"画出来的字"，看不到按钮的边界/可用状态 —— 编号给的是文字位置，
  点的是文字中心。文字不在按钮正中的界面（图标按钮、无字按钮）点不准。
- 点完的 diff 是"文字变了什么"，比 UIA 的状态 diff 粗 —— 勾选状态翻转这类
  不改文字的变化看不到，必要时用 map 再拍一张让模型自己比图。
- 它是桌面层/网页层之外的第三条路，不是替代品。UIA 读得到就用桌面层，
  是网页就用网页层，都读不到才来这儿。

依赖：rapidocr-onnxruntime（可选装，没装 map 会直接告诉你）。

用法：
  python vision.py map --window "某自绘软件" --shot
  python vision.py click --ref 3 --window "某自绘软件" --verify
  python vision.py click --ref 3 --window "某自绘软件" --yes "用户同意" --verify
"""

import argparse
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win      # noqa: E402
import guard     # noqa: E402
import ocr       # noqa: E402

OK, NEED_CONFIRM, DENIED, NOT_FOUND, ERR = 0, 2, 3, 4, 1
CHANGED = 5
STOPPED = 6

STATE = os.path.join(guard.HOME, "vision_state.json")

# 复查时允许的位置漂移：窗口内容重排过、OCR 框抖动都算在内。
# 超过这个距离还按"就近匹配"认，就可能点到同屏另一个同名文字 —— 那正是
# 这套工具最忌讳的"差不多就点"。所以匹配规则是：文字必须完全一致，
# 同名多个时取离原位置最近的那个，且距离超过 DRIFT 就拒绝。
DRIFT = 160


def stop_active():
    return os.path.exists(os.path.join(guard.HOME, "STOP"))


# ---------- 窗口与 OCR ----------

def _resolve_window(args):
    """按 --pid（优先，最稳）或 --window 标题找窗口

    优先 pid 的理由：**标题会撞车**。实测 `--window "回忆录"` 同时命中了
    WorkBuddy 聊天列表里的「回忆录」字样，抓到了错的窗口 —— 这种错不抛异常，
    只是安静地对另一个窗口操作了一整轮，比报错难查得多。
    """
    pid = getattr(args, "pid", None)
    if pid:
        try:
            return _win.find_window_by_pid(pid)
        except Exception:
            return None
    if not args.window:
        return None
    try:
        return _win.find_window(name=args.window)
    except Exception:
        return None


def _ocr_items(win, min_score):
    """截窗口 → OCR。返回 [{'text','score','cx','cy','box'}]（窗口内像素坐标）"""
    r = win.BoundingRectangle
    rect = (r.left, r.top, r.right, r.bottom)
    img = _win.grab_region(rect)
    rows = ocr.read_image_full(img)
    if rows is None:
        return None, rect          # 引擎没装
    return rows, rect


def _numbered(rows, min_score):
    """过滤 + 编号。返回编号列表（阅读顺序）"""
    items = []
    for row in rows:
        if row["score"] < min_score or not row["text"].strip():
            continue
        row["ref"] = len(items) + 1
        items.append(row)
    return items


def _annotate(img, items, path):
    """把编号框画到截图上。红框 + 黄底黑字标签"""
    from PIL import ImageDraw
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    lw = max(2, min(img.size) // 500)
    for it in items:
        xs = [p[0] for p in it["box"]]
        ys = [p[1] for p in it["box"]]
        l, t, r, b = min(xs), min(ys), max(xs), max(ys)
        d.rectangle([l, t, r, b], outline=(220, 40, 40), width=lw)
        label = "#%d" % it["ref"]
        tw = d.textlength(label) + 6
        th = lw * 6 + 4
        ly = t - th - 2 if t - th - 2 > 0 else b + 2
        d.rectangle([l, ly, l + tw, ly + th], fill=(255, 230, 0))
        d.text((l + 3, ly + 2), label, fill=(0, 0, 0))
    img.save(path)
    return path


def _save_state(title, rect, items):
    try:
        os.makedirs(guard.HOME, exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump({"window": title, "rect": list(rect),
                       "items": [{k: it[k] for k in
                                  ("ref", "text", "score", "cx", "cy")}
                                 for it in items],
                       "ts": time.time()}, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def _load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ---------- 闸门 / 留痕（与 act.py 同一套规则） ----------

def _gate(target, args, win):
    app, exe = guard.app_of_window(pid=None,
                                   title=(win.Name if win is not None else None))
    v = guard.verdict("click", target=target, app=app, exe=exe)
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


_GA_ROOT = 2


def _pid_at_point(x, y):
    """屏幕上 (x,y) 那个像素**当前属于哪个进程**。返回 pid，查不到返回 0

    为什么必须有这个：视觉层用真实鼠标点击，而 OCR 是"截目标窗口的图"得到的坐标。
    一旦目标窗口没置到最前、被别的窗口盖住，点击就会落到**盖在上面那个窗口**上 ——
    实测就踩过：目标被 Codex 盖住，点「我的」结果点进了 Codex。这是视觉层最危险的
    一种失败，所以在按下鼠标之前，必须确认"这个点现在真的属于目标窗口"。
    """
    try:
        import ctypes

        class _PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        # 🔴 必须用**独立的 WinDLL 实例**，绝不能去改 ctypes.windll.user32 的签名：
        # windll.user32 是被全进程缓存的共享对象，uiautomation 也用它。一旦给它设了
        # argtypes，uiautomation 内部调用（如 SetActive → GetAncestor）会因签名不匹配
        # 直接抛 TypeError —— 实测把整个"切前台"能力打挂。WinDLL("user32") 是另一份
        # 函数指针，改它不影响任何人。
        u = ctypes.WinDLL("user32")
        u.WindowFromPoint.restype = ctypes.c_void_p
        u.WindowFromPoint.argtypes = [_PT]
        hwnd = u.WindowFromPoint(_PT(int(x), int(y)))
        if not hwnd:
            return 0
        u.GetAncestor.restype = ctypes.c_void_p
        u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        root = u.GetAncestor(ctypes.c_void_p(hwnd), _GA_ROOT) or hwnd
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(ctypes.c_void_p(root), ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return -1        # 查不到 → 不阻断（老系统），但绝不误报"安全"


# OCR 抖动过滤：同一个词两次识别可能一个带空格标点、一个不带
# （实测「package.json」↔「packagejson」）。归一化后再比，diff 才只剩真变化。
_PUNCT = " \t　.,:;、，。：；·|/\\-_()（）[]【】'\"“”‘’!！?？"


def _norm_text(s):
    return "".join(ch for ch in (s or "") if ch not in _PUNCT).lower()


def _is_noise(s):
    """时间戳这类每帧都在跳的文字，不算"界面变化"
    """
    import re
    t = (s or "").strip()
    return bool(re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", t))


def _cursor_pos():
    try:
        import ctypes
        pt = ctypes.wintypes.POINT if hasattr(ctypes, "wintypes") else None
        # 直接用 windll，少一层依赖
        class _P(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        p = _P()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        return (p.x, p.y)
    except Exception:
        return None


def _restore_cursor(pos):
    if not pos:
        return
    try:
        import ctypes
        ctypes.windll.user32.SetCursorPos(int(pos[0]), int(pos[1]))
    except Exception:
        pass


# ---------- 子命令 ----------

def cmd_map(args):
    _win.setup_dpi()
    if args.window or getattr(args, "pid", None):
        win = _resolve_window(args)
        if win is None:
            print("没找到窗口（--window「%s」/ --pid %s）。先跑 python map.py 看有哪些窗口。"
                  % (args.window or "", getattr(args, "pid", None) or ""))
            return NOT_FOUND
        try:
            win.SetActive()
            time.sleep(0.3)
        except Exception:
            pass
        rows, rect = _ocr_items(win, 0.0)
        title = win.Name or args.window or ("pid:%d" % args.pid)
    else:
        print("vision map 需要知道是哪个窗口（--window 标题，或 --pid 进程号）——")
        print("整屏 OCR 会把任务栏/其它窗口的文字混进来，编号会互相污染。")
        return 2

    if rows is None:
        print("OCR 引擎未安装，视觉层用不了。可选安装：pip install rapidocr-onnxruntime")
        return NOT_FOUND

    items = _numbered(rows, args.min_score)
    if not items:
        print("（这个窗口没有识别到足够的文字，min_score=%.2f）" % args.min_score)
        print("  试试降低阈值：--min-score 0.3")
        return NOT_FOUND

    # 坐标换算成屏幕绝对坐标存状态（点击时以复查为准）
    items_abs = [dict(it, ax=rect[0] + it["cx"], ay=rect[1] + it["cy"])
                 for it in items]
    _save_state(title, rect, items_abs)

    print("窗口「%s」视觉编号完成，%d 处文字（OCR 引擎：%s）"
          % (title, len(items), ocr.available()))
    print("%-4s %-6s %-8s %s" % ("#", "score", "中心(屏)", "文字"))
    for it in items_abs:
        print("#%-3d %.2f   %4d,%-4d  %s"
              % (it["ref"], it["score"], it["ax"], it["ay"], it["text"]))

    if args.shot:
        r = win.BoundingRectangle
        img = _win.grab_region((r.left, r.top, r.right, r.bottom))
        path = _annotate(img, items, os.path.join(
            guard.SHOTS, "vision_map_%d.png" % int(time.time())))
        print("\n带编号截图：%s" % path)
        print("点哪个：python vision.py click --ref N --window \"%s\"" % title)
    if args.json:
        print(json.dumps([{k: it.get(k) for k in
                           ("ref", "text", "score", "ax", "ay")}
                          for it in items_abs], ensure_ascii=False))
    return OK


def cmd_click(args):
    _win.setup_dpi()
    st = _load_state()
    if st is None:
        print("还没有视觉编号的快照。先跑：python vision.py map --window \"某软件\"")
        return NOT_FOUND
    want = next((it for it in st["items"] if it["ref"] == args.ref), None)
    if want is None:
        valid = max((it["ref"] for it in st["items"]), default=0)
        print("快照里没有 #%d（有效范围 #1..#%d）。重新 map 一遍拿新编号。"
              % (args.ref, valid))
        return NOT_FOUND

    win = _resolve_window(args)
    if win is None:
        print("没找到窗口「%s」。" % (args.window or st.get("window", "")))
        return NOT_FOUND
    title = win.Name or args.window

    # ---- 复查：重新 OCR，按 文字完全一致 + 就近位置 找回这个编号 ----
    # 复查前先把窗口带回前台：它可能被别的窗口盖住/失焦，截到的是盖在上面的
    # 那个窗口的文字，复查必然"找不到"（实测：selftest 里 doctor 检查后焦点被抢）
    try:
        win.SetActive()
        time.sleep(0.2)
    except Exception:
        pass
    rows, rect = _ocr_items(win, 0.0)
    if rows is None:
        print("OCR 引擎未安装。")
        return NOT_FOUND
    cands = [r for r in rows
             if r["text"].strip() == want["text"].strip()
             and r["score"] >= 0.3]
    if not cands:
        print("复查失败：文字「%s」在当前界面上找不到了（界面变过/被遮挡）。" % want["text"])
        print("  不猜。重新跑 vision.py map 拿新编号再点。")
        _after("vision_click", "#%d %s" % (args.ref, want["text"]), "ref-not-found")
        return NOT_FOUND
    if len(cands) > 1:
        cands.sort(key=lambda r: (r["cy"] - want["cy"]) ** 2 +
                                 (r["cx"] - want["cx"]) ** 2)
    hit = cands[0]
    x, y = int(rect[0] + hit["cx"]), int(rect[1] + hit["cy"])
    moved = ((hit["cx"] - want["cx"]) ** 2 + (hit["cy"] - want["cy"]) ** 2) ** 0.5
    if moved > DRIFT:
        print("复查失败：「%s」还在，但位置从 (%d,%d) 漂到了 (%d,%d)，超过 %dpx。"
              % (want["text"], want["ax"], want["ay"], x, y, DRIFT))
        print("  界面可能重排过 —— 重新 map 一遍再点，别按旧编号硬点。")
        _after("vision_click", "#%d %s" % (args.ref, want["text"]), "drift")
        return CHANGED
    target = "#%d 「%s」 @%d,%d" % (args.ref, want["text"], x, y)

    ok, code = _gate(want["text"], args, win)
    if not ok:
        _after("vision_click", target, "blocked")
        return code

    if args.dry_run:
        print("[演练] 会点 %s。没有真的点。" % target)
        _after("vision_click", target, "dry-run")
        return OK

    # ---- 点击前文字快照（归一化），点完 diff ----
    shot = guard.shot("vision_click")
    saved = _cursor_pos()
    a = _win.uia()
    try:
        try:
            win.SetActive()
            time.sleep(0.35)
        except Exception:
            pass

        # 🔴 按鼠标之前，确认"这个点现在真的属于目标窗口"。
        # 目标没置前、被别的窗口盖住时，真实鼠标会点到盖上来那个窗口上（实测踩过：
        # 目标被 Codex 盖住，点「我的」点进了 Codex）。这类误点必须硬拦。
        target_pid = getattr(win, "ProcessId", 0)
        land_pid = _pid_at_point(x, y)
        if land_pid not in (0, -1) and target_pid and land_pid != target_pid:
            print("复查失败：要点的位置 (%d,%d) 现在被**别的程序**盖着"
                  "（那个点的进程 %s ≠ 目标进程 %s）。" % (x, y, land_pid, target_pid))
            print("  目标窗口没到最前，真实鼠标会点到别人身上 —— 拒绝点击。")
            print("  处理：先 act.py activate --window \"%s\" 置前，"
                  "把盖着的窗口挪开/最小化，再重跑。" % (args.window or ""))
            _after("vision_click", target, "covered")
            return CHANGED

        # 这类界面没有语义接口，真实鼠标是唯一路径 —— 光标保护兜底
        a.Click(x, y, waitTime=0.1)
        print("已点击 %s（视觉层，真实鼠标；光标稍后归位）" % target)
        time.sleep(args.settle)
    except Exception as e:
        print("点击失败：%r" % e)
        _after("vision_click", target, "error", {"err": repr(e)})
        return ERR
    finally:
        _restore_cursor(saved)

    if shot:
        print("  动作前截图：%s" % shot)

    code = OK
    if args.verify:
        # 复查前把窗口重新带到前台：点击可能弹了别的窗口盖上来，
        # 截到的是"盖在上面的那个窗口"的文字 —— diff 会全是噪声（实测踩过）
        try:
            win.SetActive()
            time.sleep(0.2)
        except Exception:
            pass
        rows2, _ = _ocr_items(win, 0.0)
        if rows2 is not None:
            # 归一化后比对：忽略空格/标点差异（OCR 抖动），忽略时间戳
            after_map = {}
            for r in rows2:
                if r["score"] >= 0.35 and not _is_noise(r["text"]):
                    after_map.setdefault(_norm_text(r["text"]), r["text"])
            before_map = {}
            for r in rows:
                if r["score"] >= 0.35 and not _is_noise(r["text"]):
                    before_map.setdefault(_norm_text(r["text"]), r["text"])
            added = [after_map[k] for k in after_map if k not in before_map]
            removed = [before_map[k] for k in before_map if k not in after_map]
            if added or removed:
                print("  核对：文字 %d 处变化" % (len(added) + len(removed)))
                for t in removed[:6]:
                    print("    − %s" % t[:60])
                for t in added[:6]:
                    print("    + %s" % t[:60])
            else:
                print("  核对：窗口文字没有任何变化。")
                print("    三种可能：没点中 / 效果不改文字（勾选翻转等，OCR 看不到）/ 还没渲染")
                print("    （慢界面加大 --settle；勾选类变化用 vision.py map 再拍一张比图。）")
                code = ERR
    _after("vision_click", target, "executed" if code == OK else "verify-fail",
           {"shot": shot})
    return code


def build_parser():
    ap = argparse.ArgumentParser(add_help=True,
                                 description="桌面代操作 · 视觉层（OCR 编号闭环）")
    sub = ap.add_subparsers(dest="cmd")

    m = sub.add_parser("map", help="OCR 编号 + 带编号框截图")
    m.add_argument("--window", metavar="TITLE", help="目标窗口标题")
    m.add_argument("--pid", type=int, help="按进程号锁定窗口，比标题稳（标题会撞车）")
    m.add_argument("--shot", action="store_true", help="输出带编号框的截图")
    m.add_argument("--min-score", type=float, default=0.5)
    m.add_argument("--json", action="store_true", help="末尾追加一行 JSON")

    c = sub.add_parser("click", help="按编号点（先复查再点，点完 diff）")
    c.add_argument("--ref", type=int, required=True)
    c.add_argument("--window", metavar="TITLE")
    c.add_argument("--pid", type=int, help="按进程号锁定窗口，比标题稳")
    c.add_argument("--verify", action="store_true", help="点完 OCR diff 核对")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--yes", metavar="REASON", help="用户确认原话（过危险词闸门用）")
    c.add_argument("--settle", type=float, default=0.8,
                   help="点完等几秒再核对（默认 0.8）")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        print("\n先 map 拿编号，再 click --ref N。UIA 读得到的界面请走 map.py/act.py。")
        return OK
    if stop_active() and args.cmd != "map":
        print("⛔ 紧急停止生效中 —— 这个动作没有执行。")
        print("   （map 是只读的不受影响。恢复：python stop.py off）")
        return STOPPED
    os.makedirs(guard.SHOTS, exist_ok=True)
    return {"map": cmd_map, "click": cmd_click}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
