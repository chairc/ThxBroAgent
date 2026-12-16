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

"""权限层（闸门 + 审计）

桌面自动化真正会出事的不是"点不准"，是"点对了不该点的地方"。
所以这个脚本把三件事焊死：

  1. 策略（policy.json）—— 哪些程序能碰、哪些词一出现就要停下来问人
  2. 闸门（verdict）—— 每个动作执行前跑一次，输出 allow / confirm / deny
  3. 留痕（audit.log + shots/）—— 每个动作存一张动作前的截图，事后能一帧帧回看

三种模式：
  readonly  只许看，任何动作直接拒 —— 第一次用某个软件时先这样摸清界面
  confirm   危险动作必须有 --yes 才放行（默认）
  auto      除黑名单程序外全部放行 —— 只在用户明确说"放手做"之后切

命令行：
  python guard.py --policy                看当前策略
  python guard.py --verdict click --target "删除全部" --app "记事本"
  python guard.py --mode confirm --save   改模式
  python guard.py --allow "剪映专业版"     加白名单
  python guard.py --audit 20              看最近 20 条操作留痕
  python guard.py --reset                 恢复默认策略
"""

import argparse
import ctypes
import datetime as _dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win  # noqa: E402

HOME = os.path.join(os.path.expanduser("~"), ".workbuddy", "desktop-operator")
POLICY = os.path.join(HOME, "policy.json")
AUDIT = os.path.join(HOME, "audit.log")
SHOTS = os.path.join(HOME, "shots")

DEFAULT_POLICY = {
    "version": 1,
    "mode": "confirm",
    # 空列表 = 不限制（仍然受黑名单约束）
    "app_allow": [],
    # 这些程序一律不碰。"让 AI 自己开个终端敲命令"是这类技能最大的风险源。
    "app_deny": [
        "cmd.exe", "powershell.exe", "pwsh.exe", "wt.exe", "conhost.exe",
        "regedit.exe", "regedt32.exe", "mmc.exe", "diskpart.exe",
        "diskmgmt.msc", "gpedit.msc", "secpol.msc", "certmgr.msc",
        "services.msc", "msconfig.exe", "taskmgr.exe", "autoruns.exe",
        "processhacker.exe", "procexp.exe", "windbg.exe", "x64dbg.exe",
    ],
    # 目标文字里出现这些词 → 必须人工确认。分三档风险。
    "danger_high": [
        "格式化", "清空磁盘", "恢复出厂", "抹掉", "抹除", "重置系统",
        "删除全部", "删除所有", "批量删除", "永久删除", "彻底删除",
        "转账", "汇款", "付款", "支付", "立即购买", "确认支付", "充值",
        "赎回", "清仓", "全部卖出", "确认注销", "注销账户", "解绑",
        "关闭防火墙", "禁用杀毒", "关闭保护", "允许远程",
    ],
    "danger_mid": [
        "删除", "卸载", "移除", "注销", "退出登录", "解约", "退订",
        "提交", "发布", "发送", "群发", "一键发布", "确认发送",
        "上传", "覆盖", "同步", "重置", "恢复默认", "撤销授权",
        "同意", "接受", "授权", "允许访问", "信任",
    ],
    "danger_low": ["保存", "另存为", "导出", "新建", "重命名", "移动", "修改"],
    # 动作前是否截图留痕
    "shot_before_action": True,
    "shot_keep_days": 7,
}


# ---------- 策略读写 ----------

def load_policy():
    if not os.path.exists(POLICY):
        save_policy(DEFAULT_POLICY)
        return dict(DEFAULT_POLICY)
    try:
        with open(POLICY, "r", encoding="utf-8") as f:
            p = json.load(f)
        merged = dict(DEFAULT_POLICY)
        merged.update(p or {})
        return merged
    except Exception:
        return dict(DEFAULT_POLICY)


def save_policy(p):
    os.makedirs(HOME, exist_ok=True)
    with open(POLICY, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)


# ---------- 进程探测 ----------
# 光看窗口标题不够 —— "无标题 - 记事本"和"无标题 - 终端"都可能叫"无标题"。
# 所以一路追到进程可执行文件名。

def process_name(pid):
    if not pid:
        return ""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    k = ctypes.windll.kernel32
    h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint(1024)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
    except Exception:
        pass
    finally:
        k.CloseHandle(h)
    return ""


def app_of_window(title=None, pid=None):
    """尽量搞清"现在这个窗口属于哪个程序"。返回 (显示名, exe名)

    这个函数在每一次动作前都会被调用（闸门要知道对面是谁），所以它必须快。
    拿窗口一律走 _win 里那两条纯 Win32 的路径 —— 不要自己
    GetRootControl().GetChildren() 遍历：那个调用会被慢窗口拖住几十秒，
    等于每次点一下都先罚站一分钟。实测踩过。
    """
    a = _win.uia()
    win = None
    if pid:
        win = _win.find_window_by_pid(int(pid))
    if win is None and title:
        win = _win.find_window(name=title)
    if win is None:
        try:
            win = a.GetForegroundControl()
        except Exception:
            win = None
    if win is None:
        return ("<未知>", "")
    exe = process_name(getattr(win, "ProcessId", 0))
    return ((win.Name or "").strip() or "<无标题>", exe)


# ---------- 闸门 ----------

def verdict(action, target="", app="", exe="", mode=None, extra=""):
    """给出这次动作的裁决

    返回 dict：decision = allow | confirm | deny，附带 risk 与 reason。
    """
    p = load_policy()
    mode = mode or p.get("mode", "confirm")
    action = (action or "").lower()
    blob = "%s %s %s" % (target or "", extra or "", "")

    # 只读动作永远放行
    if action in ("read", "look", "screenshot", "list", "wait", "kill"):
        return {"decision": "allow", "risk": "none", "mode": mode,
                "reason": "只读动作（%s）" % action}

    if mode == "readonly":
        return {"decision": "deny", "risk": "none", "mode": mode,
                "reason": "当前是 readonly 模式，只许观察。"
                          "确认要动手后，先执行 guard.py --mode confirm"}

    # 黑名单程序
    deny_hit = None
    for d in p.get("app_deny", []):
        if exe and exe.lower() == d.lower():
            deny_hit = exe
            break
        if app and app.strip().lower() == d.lower().replace(".exe", ""):
            deny_hit = d
            break
    if deny_hit:
        return {"decision": "deny", "risk": "high", "mode": mode,
                "reason": "「%s」在禁止操作名单里（这类程序一动手就无法挽回）" % deny_hit}

    # 白名单：非空时，只许名单内的程序
    allow = p.get("app_allow") or []
    if allow:
        hit = any((app and a.lower() in app.lower()) or
                  (exe and a.lower() in exe.lower()) for a in allow)
        if not hit:
            return {"decision": "deny", "risk": "medium", "mode": mode,
                    "reason": "当前程序「%s」不在白名单里。要放行请加：guard.py --allow \"%s\""
                              % (app or exe or "?", app or exe or "?")}

    # 危险词
    for w in p.get("danger_high", []):
        if w in blob:
            return {"decision": "confirm", "risk": "high", "mode": mode,
                    "reason": "目标里出现高危词「%s」——这类操作多半不可撤销，"
                              "必须先向用户讲清后果并拿到明确同意" % w}
    for w in p.get("danger_mid", []):
        if w in blob:
            return {"decision": "confirm", "risk": "medium", "mode": mode,
                    "reason": "目标里出现需要注意的词「%s」——确认这确实是用户要的" % w}

    if mode == "auto":
        return {"decision": "allow", "risk": "low", "mode": mode,
                "reason": "auto 模式，且未命中禁止项"}

    # confirm 模式下，普通动作直接放行；只有命中危险词才拦
    return {"decision": "allow", "risk": "low", "mode": mode,
            "reason": "未命中危险项"}


# ---------- 留痕 ----------

def _stamp():
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def shot(reason="action", region=None):
    """动作前存一张截图，返回文件路径"""
    p = load_policy()
    if not p.get("shot_before_action", True):
        return None
    try:
        os.makedirs(SHOTS, exist_ok=True)
    except Exception:
        return None
    try:
        img = _win.grab_region(region)
        safe = "".join(ch for ch in reason if ch.isalnum() or ch in "-_")[:24] or "action"
        path = os.path.join(SHOTS, "%s_%s.png" % (_stamp(), safe))
        img.save(path)
        return path
    except Exception:
        return None


def audit(entry):
    """追加一条审计记录。entry 是 dict"""
    try:
        os.makedirs(HOME, exist_ok=True)
        entry = dict(entry)
        entry["ts"] = _dt.datetime.now().isoformat(timespec="seconds")
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def read_audit(n=20):
    if not os.path.exists(AUDIT):
        return []
    try:
        with open(AUDIT, "r", encoding="utf-8") as f:
            lines = f.readlines()
        out = []
        for ln in lines[-n:]:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    continue
        return out
    except Exception:
        return []


def gc_shots():
    """删掉过期的留痕截图"""
    p = load_policy()
    days = int(p.get("shot_keep_days", 7))
    if not os.path.isdir(SHOTS):
        return 0
    cut = _dt.datetime.now() - _dt.timedelta(days=days)
    n = 0
    for fn in os.listdir(SHOTS):
        fp = os.path.join(SHOTS, fn)
        try:
            if _dt.datetime.fromtimestamp(os.path.getmtime(fp)) < cut:
                os.remove(fp)
                n += 1
        except Exception:
            continue
    return n


def timeline(n=20):
    """可视化回放：把最近 N 条留痕排成时间线，生成一份 HTML 对比报告

    每条带截图的记录把「动作前截图」嵌进去，出问题时按时间顺序一眼看到
    哪一步开始不对 —— 文本 audit 翻起来太累，这是给它配的眼睛。
    返回 HTML 文件路径。
    """
    rows = read_audit(n)
    if not rows:
        print("（暂无操作留痕）")
        return None
    os.makedirs(SHOTS, exist_ok=True)
    out = os.path.join(SHOTS, "timeline_%s.html"
                       % _dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    items = []
    for r in rows:
        shot = r.get("shot") or ""
        img = ""
        if shot and os.path.exists(shot):
            img = ('<img src="file:///%s" style="max-width:420px;'
                   'border:1px solid #ccc;border-radius:4px;margin-top:6px">'
                   % shot.replace("\\", "/"))
        color = {"executed": "#1a7f37", "dry-run": "#777",
                 "blocked": "#b42318", "verify-fail": "#b42318",
                 "error": "#b42318"}.get(r.get("decision", ""), "#333")
        items.append(
            '<li style="margin:14px 0;list-style:none">'
            '<span style="color:#888;font-family:monospace">%s</span> &nbsp;'
            '<b style="color:%s">%s</b> &nbsp; %s &nbsp;'
            '<span style="color:#555">[%s]</span>%s</li>'
            % (r.get("ts", ""), color, r.get("action", ""),
               (r.get("target", "") or "")[:60],
               r.get("decision", ""), img))
    html = ('<!doctype html><meta charset="utf-8">'
            '<title>desktop-operator 操作时间线</title>'
            '<body style="font-family:system-ui;max-width:760px;margin:24px auto">'
            '<h2>操作时间线（最近 %d 条）</h2><ul style="padding:0">%s</ul>'
            '</body>' % (len(rows), "".join(items)))
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("最近 %d 条留痕（文本版）：" % len(rows))
    for r in rows:
        print("  %s  %-12s %-30s %s" % (r.get("ts", "")[:19],
                                        r.get("action", ""),
                                        (r.get("target", "") or "")[:30],
                                        r.get("decision", "")))
    print("\n可视化回放（含动作前截图）已生成：")
    print("  %s" % out)
    return out


# ---------- CLI ----------

def main():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · 权限闸门")
    ap.add_argument("--policy", action="store_true", help="打印当前策略")
    ap.add_argument("--verdict", metavar="ACTION",
                    help="裁决一个动作：click/type/key/scroll/drag/activate …")
    ap.add_argument("--target", default="", help="动作目标文字（按钮名、输入内容、菜单项）")
    ap.add_argument("--app", default="", help="目标程序显示名")
    ap.add_argument("--exe", default="", help="目标程序 exe 名")
    ap.add_argument("--extra", default="", help="补充说明，也会参与危险词匹配")
    ap.add_argument("--mode", choices=["readonly", "confirm", "auto"], help="改模式")
    ap.add_argument("--allow", metavar="APP", help="加进白名单")
    ap.add_argument("--deny", metavar="EXE", help="加进黑名单")
    ap.add_argument("--rm-allow", metavar="APP", help="移出白名单")
    ap.add_argument("--no-allowlist", action="store_true", help="清空白名单（=不限制）")
    ap.add_argument("--audit", type=int, metavar="N", help="看最近 N 条留痕")
    ap.add_argument("--timeline", type=int, metavar="N",
                    help="可视化回放：最近 N 条留痕生成带截图的 HTML 时间线")
    ap.add_argument("--where", action="store_true", help="现在前台是什么程序")
    ap.add_argument("--reset", action="store_true", help="恢复默认策略")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    p = load_policy()

    if args.reset:
        save_policy(DEFAULT_POLICY)
        print("已恢复默认策略。模式 = %s" % DEFAULT_POLICY["mode"])
        return

    if args.mode:
        p["mode"] = args.mode
        save_policy(p)
        print("模式已改为：%s" % args.mode)
        return

    if args.no_allowlist:
        p["app_allow"] = []
        save_policy(p)
        print("白名单已清空（= 除黑名单外都可操作）")
        return

    if args.allow:
        lst = p.get("app_allow") or []
        if args.allow not in lst:
            lst.append(args.allow)
        p["app_allow"] = lst
        save_policy(p)
        print("已加入白名单：%s\n当前白名单：%s" % (args.allow, lst))
        return

    if args.rm_allow:
        lst = [x for x in (p.get("app_allow") or []) if x != args.rm_allow]
        p["app_allow"] = lst
        save_policy(p)
        print("已移出白名单：%s\n当前白名单：%s" % (args.rm_allow, lst))
        return

    if args.deny:
        lst = p.get("app_deny") or []
        if args.deny not in lst:
            lst.append(args.deny)
        p["app_deny"] = lst
        save_policy(p)
        print("已加入黑名单：%s" % args.deny)
        return

    if args.timeline is not None:
        timeline(args.timeline)
        return

    if args.audit is not None:
        rows = read_audit(args.audit)
        if not rows:
            print("（暂无操作留痕）")
            return
        if args.json:
            _win.emit(rows, True)
            return
        print("最近 %d 条操作留痕：" % len(rows))
        for r in rows:
            print("  %s  %-8s %-22s %s" % (r.get("ts", "")[:19], r.get("action", ""),
                                           (r.get("target", "") or "")[:22],
                                           r.get("decision", "")))
        return

    if args.where:
        name, exe = app_of_window()
        info = {"window": name, "exe": exe, "mode": p.get("mode"),
                "in_deny": exe.lower() in [d.lower() for d in p.get("app_deny", [])]}
        _win.emit(info, args.json)
        if not args.json:
            print("前台窗口：%s\n进程：%s\n模式：%s\n是否在黑名单：%s"
                  % (info["window"], info["exe"] or "<未知>",
                     info["mode"], "是" if info["in_deny"] else "否"))
        return

    if args.verdict:
        v = verdict(args.verdict, args.target, args.app, args.exe, extra=args.extra)
        _win.emit(v, args.json)
        if not args.json:
            label = {"allow": "放行", "confirm": "需确认", "deny": "拒绝"}[v["decision"]]
            print("裁决：%s（风险 %s）\n原因：%s" % (label, v["risk"], v["reason"]))
        # 非 allow 用非零退出码，方便脚本判断
        sys.exit(0 if v["decision"] == "allow" else (2 if v["decision"] == "confirm" else 3))

    if args.policy or True:
        if args.json:
            _win.emit(p, True)
            return
        print("桌面代操作 · 当前策略")
        print("  存放位置 : %s" % POLICY)
        print("  模式     : %s" % p.get("mode"))
        print("  白名单   : %s" % (p.get("app_allow") or "（空 = 不限制）"))
        print("  黑名单   : %d 项（%s …）"
              % (len(p.get("app_deny", [])),
                 "、".join(p.get("app_deny", [])[:5])))
        print("  高危词   : %d 个（%s …）"
              % (len(p.get("danger_high", [])), "、".join(p.get("danger_high", [])[:6])))
        print("  中危词   : %d 个" % len(p.get("danger_mid", [])))
        print("  动作留痕 : %s（保留 %s 天）"
              % ("开" if p.get("shot_before_action") else "关", p.get("shot_keep_days")))
        print("  留痕目录 : %s" % SHOTS)
        print("  审计日志 : %s" % AUDIT)
        return


if __name__ == "__main__":
    main()
