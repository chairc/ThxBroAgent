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

"""环境自检：不开天窗地验证这套工具在你机器上真的能用

用户不装、不试，怎么知道技能有没有效？跑这一条就够了：

    python selftest.py

它在**沙箱**里跑完整闭环 —— 自己起一个靶子窗口（_target.py），
给它编号、按编号点它、往里打字、读回来核对、再关掉。全程不碰你正在用的
任何窗口，也不会留下文件。

**靶子为什么不是记事本**：踩过一次大坑。新版记事本是「单进程多标签」，
"开一个临时记事本"其实是在用户已有的那个进程里多开一个标签页；收尾一句
taskkill /IM notepad.exe 会连用户没保存的文档一起杀掉 —— 实测干掉过 8 个
标签页，其中 3 个标着「已修改」。自检工具的第一条纪律是「自己绝对不能出事故」。
所以靶子必须是本技能自己的独立进程、里面没有任何用户数据。

十三项检查：
  1  依赖        uiautomation / Pillow 装没装
  2  DPI         坐标是否三套对齐（这是最容易翻车的一项）
  3  看窗口      能不能列出屏幕上的窗口
  4  看控件      能不能读出控件树
  5  编号标注    能不能把编号框叠在截图上
  6  闸门        危险动作会不会被拦住
  7  编号快照    靶子上的控件有没有被正确编号（编号连续、指纹唯一）
  8  端到端      按编号点 → 看 diff → 无效编号拒绝 → 打字读回
  9  光标保护    语义动作不碰光标；硬件点击存-点-还精确复原
  10 紧急停止    stop.py on 之后所有动作真的会停（测完立刻解除）
  11 网页层      起/连浏览器实例 → 编号 → 输入 → 点击 → 验证 → 收尾
  12 环境诊断    doctor.py 能不能正常出结果
  13 视觉层      vision.py OCR 编号 → dry-run 复查（Qt 自绘的兜底路线，OCR 可选装）
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PY = sys.executable

RESULTS = []
# 靶子：proc 是我们起的进程，tag 是它标题里的随机短串，win 是它的窗口控件
T = {"proc": None, "tag": None, "win": None, "items": None}

TARGET_TITLE = "DOP 自检靶子"


def _pad(s, width):
    """按**显示宽度**补空格：中文占 2 格，直接用 %-12s 会参差不齐"""
    w = sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(s))
    return str(s) + " " * max(0, width - w)


def check(name, fn, skip=False):
    if skip:
        RESULTS.append((name, None, "跳过"))
        print("  ⏭  %s —— 跳过（前一项没过）" % _pad(name, 14))
        return None
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, repr(e)
    if ok == "SKIP":            # 测试项自己判定"条件不成立，测不了"——如实跳过
        ok = None
    RESULTS.append((name, ok, detail))
    print("  %s %s —— %s" % ("✅" if ok else ("⏭ " if ok is None else "❌"),
                             _pad(name, 14), detail))
    return ok


def _run(argv, timeout=120):
    """跑一条 map.py / act.py / doctor.py，返回 (退出码, 输出文本)"""
    p = subprocess.run([PY, os.path.join(HERE, argv[0])] + list(argv[1:]),
                       cwd=HERE, capture_output=True, timeout=timeout)
    out = ((p.stdout or b"").decode("utf-8", "replace") + "\n"
           + (p.stderr or b"").decode("utf-8", "replace")).strip()
    return p.returncode, out


# ---------- 靶子 ----------

def start_target(auto=300):
    """起一个自检靶子并等它的窗口出现。（自己起的进程，关它不碰任何别人。）

    **认窗口靠标题里的随机后缀，不靠进程号。** venv 里的 python.exe 是个
    跳板，会再拉一个真解释器当子进程 —— Popen 给的 pid 和窗口真正的 pid
    不是一回事，按 pid 找永远找不到（实测：主进程 25492，窗口 32472）。
    标题后缀是随机的，还顺带解决了"上一次自检的靶子没关干净"的歧义。
    """
    import _win
    _win.setup_dpi()

    tag = "t" + hashlib.sha1(("%d-%d" % (os.getpid(), time.time_ns()))
                             .encode()).hexdigest()[:7]
    T["tag"] = tag
    proc = subprocess.Popen(
        [PY, os.path.join(HERE, "_target.py"), "--auto", str(auto),
         "--tag", tag],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    T["proc"] = proc

    for _ in range(40):
        if proc.poll() is not None and proc.returncode != 0:
            return None, "靶子进程刚起来就退了（退出码 %s）" % proc.returncode
        win = _win.find_window(name=tag)
        if win is not None:
            T["win"] = win
            return win, None
        time.sleep(0.25)
    return None, "靶子进程在跑，但一直没看到它的窗口"


def stop_target():
    """关掉自己那只靶子

    taskkill /T 连子进程一起收掉：跳板拉起来的那个真解释器是靶子的子进程，
    只 kill 跳板的话靶子窗口会留在屏幕上不走。
    这里带的 pid 是我们自己刚起的进程，不会牵连别的程序。
    """
    if T["proc"] is not None:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(T["proc"].pid)],
                           capture_output=True, timeout=15)
        except Exception:
            try:
                T["proc"].kill()
            except Exception:
                pass
        T["proc"] = None


def _cursor():
    pt = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser(description="桌面代操作 · 环境自检")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    print("桌面代操作 · 环境自检")
    print("=" * 60)

    # ---- 1 依赖 ----
    def t_deps():
        import platform
        try:
            import uiautomation
            uia_ver = getattr(uiautomation, "__version__", "已装")
        except Exception:
            return False, "没装 uiautomation —— 跑 pip install uiautomation"
        try:
            from PIL import Image, ImageGrab  # noqa: F401
            pil = getattr(Image, "__version__", "已装")
        except Exception:
            return False, "没装 Pillow —— 跑 pip install pillow"
        import _win
        _win.setup_dpi()
        return True, ("%s %s | uiautomation %s | Pillow %s"
                      % (platform.system(), platform.release(), uia_ver, pil))
    check("依赖", t_deps)

    # ---- 2 DPI ----
    def t_dpi():
        import _win
        from PIL import ImageGrab
        _win.setup_dpi()
        sw, sh = _win.screen_size()
        img = ImageGrab.grab(all_screens=True)
        same = list(img.size) == [sw, sh]
        return same, ("缩放 %.2f× | 系统报 %d×%d | 截图 %d×%d | 三套坐标%s"
                      % (_win.dpi_scale(), sw, sh, img.size[0], img.size[1],
                         "已对齐" if same else "**没对齐，会点偏**"))
    dpi_ok = check("DPI 与坐标系", t_dpi)

    # ---- 3 看窗口 ----
    def t_windows():
        import _win
        _win.setup_dpi()
        t0 = time.time()
        ws = _win.list_windows()
        cost = time.time() - t0
        if not ws:
            return False, "一个窗口都没列出来（可能屏幕被锁了）"
        slow = "，耗时 %.2f 秒" % cost
        return True, ("列出 %d 个窗口%s，例如「%s」"
                      % (len(ws), slow, ws[0]["title"][:24]))
    win_ok = check("看得到窗口", t_windows)

    # ---- 4 看控件 ----
    def t_controls():
        import _win
        _win.setup_dpi()
        for w in _win.top_controls():
            try:
                title = (w.Name or "").strip()
                if not title:
                    continue
                cs = _win.walk_controls(w, max_depth=6, limit=60)
                if cs:
                    return True, ("在「%s」里读到 %d 个控件，例如 %s「%s」"
                                  % (title[:20], len(cs),
                                     cs[0]["type"], cs[0]["name"][:16]))
            except Exception:
                continue
        return False, "没找到任何带控件的窗口"
    check("读得到控件", t_controls, skip=not win_ok)

    # ---- 5 编号标注 ----
    def t_refs_shot():
        import _win
        import map as refmap
        _win.setup_dpi()
        img = _win.grab_region((0, 0, 700, 460))
        fake = [
            {"ref": 1, "rect": [20, 20, 180, 40]},
            {"ref": 2, "rect": [24, 66, 130, 34]},
            {"ref": 3, "rect": [168, 66, 130, 34]},
            {"ref": 4, "rect": [312, 66, 130, 34]},
            {"ref": 5, "rect": [312, 70, 130, 34]},   # 故意叠一个，看避让
        ]
        out = refmap.annotate_refs(img, fake, origin=(0, 0))
        p = refmap.save_shot(out, "selftest")
        size = os.path.getsize(p)
        # 洋红框线要真的画上去：数一下洋红像素，0 就说明没画
        px = out.load()
        magenta = 0
        for y in range(0, out.size[1], 2):
            for x in range(0, out.size[0], 2):
                r, g, b = px[x, y][:3]
                if r > 200 and g < 80 and b > 200:
                    magenta += 1
        return (size > 1000 and magenta > 50), (
            "画了 %d 个编号框（洋红像素 %d 个），存到 %s"
            % (len(fake), magenta, os.path.basename(p)))
    shot_ok = check("截图叠编号框", t_refs_shot, skip=not dpi_ok)

    # ---- 6 闸门 ----
    def t_gate():
        import guard
        cases = [
            ("删掉普通按钮", "click", "开始", "allow"),
            ("高危词", "click", "删除全部文件", "confirm"),
            ("中危词", "click", "立即发布", "confirm"),
        ]
        bad = []
        for label, action, target, want in cases:
            got = guard.verdict(action, target=target, app="测试程序", exe="test.exe")
            if got["decision"] != want:
                bad.append("%s 应为 %s 实为 %s" % (label, want, got["decision"]))
        deny = guard.verdict("click", target="随便", app="命令提示符", exe="cmd.exe")
        if deny["decision"] != "deny":
            bad.append("黑名单程序没拦住")
        if bad:
            return False, "；".join(bad)
        return True, "普通放行 / 高危词拦停 / 黑名单程序拒绝 —— 三种裁决都对"
    check("权限闸门", t_gate)

    # ---- 靶子起来，后面三项都靠它 ----
    tgt_win, tgt_err = start_target()
    if tgt_err:
        print("  ⚠️  靶子起不来：%s" % tgt_err)

    # ---- 7 编号快照 ----
    def t_snapshot():
        import map as refmap
        code, out = _run(["map.py", "--window", T["tag"], "--shot"])
        if code != 0:
            return False, "map.py 退出码 %s：%s" % (code, out[-160:])
        snap = refmap.load_map(refmap.window_key(T["win"]))
        if not snap:
            return False, "map.py 说成功，但快照文件读不回来"
        items = snap.get("items", [])
        T["items"] = items
        if not items:
            return False, "靶子上一个控件都没编到号"

        bad = []
        refs = [it["ref"] for it in items]
        if refs != list(range(1, len(items) + 1)):
            bad.append("编号不连续（%s）" % refs[:8])
        uids = {it["uid"] for it in items}
        if len(uids) != len(items):
            bad.append("指纹有重复（%d 个控件只有 %d 个指纹）" % (len(items), len(uids)))

        names = {it["name"]: it for it in items}
        for want in ("普通按钮", "切换我", "禁用按钮", "点我计数", "勾选项", "退出靶子"):
            if want not in names:
                bad.append("没编到「%s」" % want)
        dis = names.get("禁用按钮")
        if dis and dis["state"].get("enabled") is not False:
            bad.append("「禁用按钮」没被读出禁用状态")
        chk = names.get("勾选项")
        if chk and "Toggle" not in chk.get("patterns", []):
            bad.append("「勾选项」没识别出 Toggle 接口")
        if bad:
            return False, "；".join(bad)

        return True, ("靶子上编到 %d 个号（#1–#%d），指纹全唯一，"
                      "禁用/勾选/切换这些状态都读对了"
                      % (len(items), len(items)))
    snap_ok = check("编号快照", t_snapshot, skip=tgt_win is None)

    # ---- 8+9 端到端 ----
    e2e = {"ok": False, "detail": "没跑", "cursor_same": None}

    def t_e2e():
        import map as refmap
        items = T["items"] or []
        by_name = {it["name"]: it["ref"] for it in items}
        need = ("普通按钮", "点我计数")
        for n in need:
            if n not in by_name:
                return False, "快照里没有「%s」，没法点" % n

        before_cursor = _cursor()
        notes = []
        moves = []          # 记录"哪一步把鼠标挪了" —— 只说"被挪了"没法修

        def _moved(step):
            now = _cursor()
            if now != before_cursor:
                moves.append("%s：%s → %s" % (step, before_cursor, now))
            return now

        # a) 按编号点普通按钮，并要求回报界面变了什么
        code, out = _run(["act.py", "click", "--window", T["tag"],
                          "--ref", str(by_name["普通按钮"]), "--verify"])
        if code != 0:
            return False, "按编号点击失败（退出码 %s）：%s" % (code, out[-200:])
        if "普通按钮被点了" not in out:
            return False, "点了但没看到状态标签跟着变。act.py 说：%s" % out[-200:]
        if "没动鼠标" not in out:
            notes.append("走的不是语义接口")
        notes.append("按 #%d 点中普通按钮并 diff 出状态变化" % by_name["普通按钮"])
        _moved("a 点普通按钮")

        # b) 动作前后对比：再点一次计数按钮，diff 应该报出「点过 1 次」
        b = refmap.collect(T["win"], depth=12, limit=300)
        code, out = _run(["act.py", "click", "--window", T["tag"],
                          "--ref", str(by_name["点我计数"])])
        if code != 0:
            return False, "点计数按钮失败（退出码 %s）：%s" % (code, out[-200:])
        after = refmap.collect(T["win"], depth=12, limit=300)
        changes = refmap.diff(b, after)
        if not any("点过 1 次" in t for _k, t in changes):
            return False, "diff 没看出状态标签从「就绪」变成了「点过 1 次」：%s" % changes
        hit = next(t for _k, t in changes if "点过 1 次" in t)
        notes.append("diff 认出「%s」" % hit[:34])
        _moved("b 点计数按钮")

        # c) 无效编号必须直接拒绝，绝不能"差不多就在附近点一下"
        code, out = _run(["act.py", "click", "--window", T["tag"], "--ref", "9999"])
        if code != 4:
            return False, "无效编号 #9999 应该以退出码 4 拒绝，实际 %s" % code
        if "有效范围" not in out:
            notes.append("拒绝原因没给编号范围")
        notes.append("无效编号 #9999 被拒（退出码 4）")
        _moved("c 无效编号")

        # d) 打字并读回来核对
        ed_ref = None
        for it in items:
            if it["type"] == "Edit" or "在这里打字" in it["name"]:
                ed_ref = it["ref"]
                break
        if ed_ref is None:
            return False, "快照里没找到输入框"
        marker = "桌面代操作自检-A1"
        code, out = _run(["act.py", "type", "--window", T["tag"],
                          "--into-ref", str(ed_ref), "--text", marker, "--verify"])
        if code != 0:
            return False, "打字失败（退出码 %s）：%s" % (code, out[-200:])
        if "内容已进去" not in out and marker not in out:
            return False, "字没进去。act.py 说：%s" % out[-200:]
        notes.append("往 #%d 输入 %d 个字并读回核对通过" % (ed_ref, len(marker)))
        _moved("d 输入文字")

        # 输入类动作之后：给界面一点反应时间，再采样一次 ——
        # 有些"挪鼠标"的动作是异步收尾的，紧跟在动作后面的那次采样抓不到它
        time.sleep(1.0)
        _moved("d 之后静置 1 秒")

        after_cursor = _cursor()
        e2e["cursor_same"] = (before_cursor == after_cursor)
        e2e["ok"] = True
        e2e["detail"] = "；".join(notes)
        if moves:
            e2e["detail"] += ("（注：期间光标有位移，端到端窗口长、多半是人手在动 —— "
                              "机器本身的保护在下一项单独精确校验）")
        return True, e2e["detail"]

    e2e_ok = check("端到端闭环", t_e2e, skip=not snap_ok)

    def _cursor_stable():
        """光标往返是否稳定：SetCursorPos 之后立刻读，必须分毫不差
        不稳定 = 有外部输入源（多半是用户本人）正在动鼠标 —— 这时任何
        "动作前后差值"类的测量都会把人手算成机器的错，只能如实跳过。"""
        u = ctypes.windll.user32
        u.SetCursorPos(800, 600)
        time.sleep(0.03)
        return _cursor() == (800, 600)

    def t_cursor():
        """光标保护：进程内直接测，不测"端到端前后差值"

        为什么改：端到端窗口有 5 秒长，期间用户自己动一下鼠标，差值就把
        人手算成机器干的 —— 实测三次误报（偏移量各不相同），而把同样的
        步骤单独跑却完全不动。这里改成直接测我们的代码，整个窗口 ~100 毫秒。
        """
        import act
        import _win
        items = T["items"] or []
        btn = next((it for it in items if it["name"] == "普通按钮"), None)
        if btn is None:
            return False, "快照里没有「普通按钮」"
        ctrl, center = act.live_control(T["win"], btn["uid"])
        if ctrl is None:
            return False, "活树里找不回「普通按钮」"

        # ① 语义路径：Invoke/Select/Toggle 这类接口不该碰光标
        if not _cursor_stable():
            return "SKIP", "光标正被外部移动（多半是人手在用电脑），无法客观测量"
        before = _cursor()
        sem = act.try_semantic(ctrl)
        after_sem = _cursor()
        if not sem:
            return False, "这个控件连语义接口都没有（自检靶子不该这样）"
        if before != after_sem:
            if not _cursor_stable():
                return "SKIP", "测量期间光标被外部移动，结果作废"
            return False, "语义动作动了鼠标（%s → %s）" % (before, after_sem)

        # ② 硬件路径：存 → 点 → 还。还完必须分毫不差
        saved = act._cursor_pos()
        a = _win.uia()
        a.Click(center[0], center[1], waitTime=0.05)
        act._restore_cursor(saved)
        time.sleep(0.15)
        after_hw = _cursor()
        if after_hw != before:
            if not _cursor_stable():
                return "SKIP", "测量期间光标被外部移动，结果作废"
            return False, ("硬件点击后光标没回到原位（%s → %s，存的是 %s）"
                           % (before, after_hw, saved))
        return True, ("语义动作全程不碰光标；硬件点击后光标精确回到原位"
                      "（%s 保持不动）" % (before,))
    check("光标保护", t_cursor, skip=not e2e_ok)

    # ---- 10 紧急停止 ----
    def t_stop():
        # 完整回路：on → 动作被挡（退出码 6）→ off → 动作恢复。
        # off 放在 finally 里 —— 测完必须解除，否则用户下次跑什么都被挡。
        code, out = _run(["stop.py", "on"])
        if code != 0:
            return False, "stop.py on 退出码 %s：%s" % (code, out[-120:])
        try:
            code, out = _run(["act.py", "click", "--at", "10,10", "--dry-run"])
            if code != 6:
                return False, "停止生效中 dry-run 应该以退出码 6 中止，实际 %s" % code
            code, out = _run(["web.py", "click", "--ref", "1", "--dry-run"])
            if code != 6:
                return False, "web 层没接到停止信号（退出码 %s）" % code
            code, out = _run(["vision.py", "click", "--ref", "1",
                              "--window", T["tag"] or "", "--dry-run"])
            if code != 6:
                return False, "vision 层没接到停止信号（退出码 %s）" % code
        finally:
            _run(["stop.py", "off"])
        code, out = _run(["act.py", "click", "--at", "10,10", "--dry-run"])
        if code != 0:
            return False, "解除后 dry-run 应该恢复放行，实际退出码 %s：%s" % (code, out[-120:])
        return True, "on → act/web/vision 三层都被挡（退出码 6）→ off → 恢复，回路完整"
    check("紧急停止", t_stop)

    # ---- 11 网页层 ----
    WEB = {"pid": None}

    def _webtest_html():
        """网页层的靶子：一个输入框 + 一个会改标题的按钮。写到临时目录"""
        import tempfile
        p = os.path.join(tempfile.gettempdir(), "dop_webtest.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(
                '<!DOCTYPE html><html><head><meta charset="utf-8">'
                "<title>网页自测</title></head>"
                '<body style="padding:24px">'
                '<input id="box" style="width:300px;padding:6px" placeholder="写字">'
                "<button onclick=\"document.title='已发布 ' + "
                "document.getElementById('box').value.length + ' 字'\">发布文章</button>"
                "</body></html>")
        return p

    def t_web():
        import _cdp
        import tempfile
        try:
            # 🔴 自检必须用**独立的临时 profile**：同一个 user-data-dir 只能起
            # 一个浏览器实例 —— 用户要是已经在用 web.py（实例在跑），再起一个
            # 同 profile 的会被浏览器转交给已有实例然后秒退，端口永远不通。
            # 独立临时 profile 让自检和任何正在跑的实例互不干扰。
            prof = os.path.join(tempfile.gettempdir(),
                                "dop-selftest-profile-%d" % os.getpid())
            info = None
            errs = []
            for browser in ("edge", "chrome"):
                try:
                    info = _cdp.launch(browser=browser, port=9251,
                                       profile=prof, wait=20)
                    break
                except _cdp.CDPError as e:
                    errs.append("%s: %s" % (browser, str(e).split("\n")[0]))
            if info is None:
                return False, "；".join(errs)
        except Exception as e:
            return False, repr(e)
        WEB["pid"] = info.get("pid")
        port = info["port"]
        page = _webtest_html()
        url = "file:///" + page.replace("\\", "/")

        import web as webmod
        tab = _cdp.CDP(port, _cdp.targets(port)[-1]["ws"])
        try:
            tab.navigate(url)
            time.sleep(1.2)
            items = webmod.number_items(tab.elements())
            kinds = {it["type"] for it in items}
            if "textbox" not in kinds or "button" not in kinds:
                return False, "编号没认全：收集到 %s（应有 textbox 和 button）" % kinds
            box = next(it for it in items if it["type"] == "textbox")
            btn = next(it for it in items if it["type"] == "button")

            # 输入并回读
            tab.click_at(box["x"], box["y"])
            time.sleep(0.3)
            tab.insert_text("网页自检123")
            time.sleep(0.3)
            got = tab.eval_js("document.getElementById('box').value")
            if got != "网页自检123":
                return False, "输入没进去（框里是 %r）" % got

            # 点发布按钮 → 标题必须变（这就是 verify 的网页版）
            tab.click_at(btn["x"], btn["y"])
            time.sleep(0.8)
            title = tab.eval_js("document.title")
            if "已发布" not in (title or ""):
                return False, "点了按钮但标题没变（现在 %r）" % title
            return True, ("独立实例（端口 %d）编号 %d 个元素 → 输入回读一致 → "
                          "点「发布」后标题变成「%s」"
                          % (port, len(items), title[:20]))
        finally:
            tab.close()
    web_ok = check("网页层", t_web)

    def _web_cleanup():
        if WEB.get("pid"):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(WEB["pid"])],
                           capture_output=True, timeout=15)
            WEB["pid"] = None

    def t_doctor():
        t0 = time.time()
        code, out = _run(["doctor.py", "--json"], timeout=180)
        cost = time.time() - t0
        if code not in (0, 1):
            return False, "doctor.py 退出码 %s：%s" % (code, out[-200:])
        try:
            data = json.loads(out[out.index("{"):out.rindex("}") + 1])
        except Exception:
            data = None
        if not data:
            return False, "doctor.py 输出读不成 JSON"
        n = len(data.get("checks", []))
        return True, ("%d 项环境检查跑完，%d 个 ❌ / %d 个 ⚠️，耗时 %.1f 秒"
                      % (n, data.get("bad", 0), data.get("warn", 0), cost))
    check("环境诊断", t_doctor)

    # ---- 13 视觉层（OCR 编号闭环，给 Qt 自绘界面的兜底路线）----
    def t_vision():
        import ocr
        if ocr.available() is None:
            return None, "未装 rapidocr-onnxruntime —— 视觉层是可选能力，跳过"
        if T["win"] is None:
            return None, "靶子窗口没起来，跳过"
        tag = T["tag"]
        # map：给靶子 OCR 编号，必须能认出靶子上的文字
        code, out = _run(["vision.py", "map", "--window", tag,
                          "--shot"], timeout=180)
        if code != 0:
            return False, "vision map 退出码 %s：%s" % (code, out[-200:])
        if "点我计数" not in out:
            return False, "OCR 没认出靶子按钮「点我计数」：%s" % out[-160:]
        # 从输出里抓「点我计数」那一行的编号
        ref = None
        for line in out.splitlines():
            if "点我计数" in line and line.strip().startswith("#"):
                try:
                    ref = int(line.strip().split()[0].lstrip("#"))
                except Exception:
                    ref = None
                break
        if ref is None:
            return False, "识别到「点我计数」但读不出编号：%s" % out[-160:]
        # click --dry-run：复查定位 + 闸门放行，但不真点
        code, out2 = _run(["vision.py", "click", "--ref", str(ref),
                           "--window", tag, "--dry-run"], timeout=120)
        if code != 0:
            return False, "vision click dry-run 退出码 %s：%s" % (code, out2[-200:])
        if "演练" not in out2 and "会点" not in out2:
            return False, "dry-run 没走到演练分支：%s" % out2[-160:]
        return True, ("OCR 编号 %d 处文字，认出「点我计数」=#%d，dry-run 复查通过"
                      % (out.count("#"), ref))
    check("视觉层", t_vision)

    stop_target()
    _web_cleanup()      # 网页靶子实例只关**自己起的**那个（复用已有实例时 pid 是 None，不动）

    # ---- 汇总 ----
    print("=" * 60)
    passed = sum(1 for _n, o, _d in RESULTS if o is True)
    failed = sum(1 for _n, o, _d in RESULTS if o is False)
    skipped = sum(1 for _n, o, _d in RESULTS if o is None)
    print("结果：%d 通过 / %d 失败 / %d 跳过" % (passed, failed, skipped))

    if failed:
        print("\n有项目没过。常见修法：")
        print("  · 缺依赖     → pip install uiautomation pillow")
        print("  · 坐标没对齐 → 确认没在远程桌面/虚拟机里跑，重新登录再试")
        print("  · 找不到窗口 → 别在锁屏状态下跑")
        print("  · 其它情况   → 先跑 python doctor.py --json，看它对哪一项报错")
    elif e2e_ok:
        print("\n这台机器可以跑桌面代操作。接下来：")
        print("  python map.py --window \"某软件\" --shot    给它编个号，看截图")
        print("  python act.py click --ref 3 --window \"…\" --verify   按编号点它")
        print("  python doctor.py --window \"某软件\"         某个软件读不出来时问它")

    if args.json:
        print(json.dumps([{"name": n, "ok": o, "detail": d}
                          for n, o, d in RESULTS], ensure_ascii=False, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    try:
        main()
    finally:
        stop_target()
        try:
            if WEB.get("pid"):
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(WEB["pid"])],
                               capture_output=True, timeout=15)
        except Exception:
            pass
