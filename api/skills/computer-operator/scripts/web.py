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

"""浏览器代操作：接管一个**属于本技能**的浏览器实例，按编号点网页

和桌面层同一个哲学，换成网页的说法：
  · 编号而不是坐标 —— web.py map 给页面上的可点元素编号，click --ref N 执行前
    会重新收集一遍元素按指纹复查，对不上就拒绝（页面是活的，快照会过期）。
  · 不碰用户的浏览器 —— 实例是我们自己起的、profile 在技能自己的目录里，
    登录一次长期有效。用户正开着的浏览器不受影响。
  · 每个动作前过 guard 闸门 —— 网页上的「发布 / 删除 / 提交」一样会拦。

用法：
  python web.py list                              看现在开了哪些标签页
  python web.py open --url "https://…"            开个新页（实例没起会自动起）
  python web.py map --tab 0                       给当前页的可点元素编号
  python web.py shot --tab 0                      截图（存 shots 目录）
  python web.py click --tab 0 --ref 5 --verify    按编号点
  python web.py type --tab 0 --ref 3 --text "…"   点进输入框再输入
  python web.py key --tab 0 --press enter
  python web.py front --tab 0                     把这个标签页置顶（后台标签截图全白时用它）
"""

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _cdp     # noqa: E402
import guard    # noqa: E402

OK, NEED_CONFIRM, DENIED, NOT_FOUND, ERR = 0, 2, 3, 4, 1
STOPPED = 6      # 紧急停止已触发（stop.py on 之后，任何动作都会被挡）

WEBMAPS = os.path.join(guard.HOME, "webmaps")


# ---------- 紧急停止 ----------
# 一次 CLI 调用 = 一个动作，所以在入口查一次就够。
# 停止标记放在技能自己的目录里：用户（或上层 Agent）随时能放、随时能撤。

def stop_file():
    return os.path.join(guard.HOME, "STOP")


def stopped():
    return os.path.exists(stop_file())


# ---------- 快照存取 ----------

def _slug(url):
    import hashlib
    return hashlib.sha1((url or "").encode()).hexdigest()[:12]


def save_snapshot(meta, items):
    """把这次 map 的结果存下来。key 是当时的 URL —— click 时按 URL 找回来
    meta 在连接还开着的时候取好传进来（连接关了就取不到了）。"""
    os.makedirs(WEBMAPS, exist_ok=True)
    slug = _slug(meta.get("url"))
    data = {"url": meta.get("url"), "title": meta.get("title"),
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "items": items}
    with open(os.path.join(WEBMAPS, slug + ".json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    # 记一份「最近快照」索引：URL 变了但站点没变时，click 退而求其次按 origin 找
    with open(os.path.join(WEBMAPS, "_latest.json"), "w", encoding="utf-8") as f:
        json.dump({"slug": slug, "origin": _origin(meta.get("url"))}, f,
                  ensure_ascii=False)
    return slug, meta


def load_snapshot(url):
    """按 URL 精确找；找不到退回同源（同站点）最近一份。返回 (data, 提示)"""
    candidates = []
    exact = os.path.join(WEBMAPS, _slug(url) + ".json")
    if os.path.isfile(exact):
        candidates.append((exact, "精确匹配本页 URL"))
    try:
        with open(os.path.join(WEBMAPS, "_latest.json"), encoding="utf-8") as f:
            latest = json.load(f)
        if latest.get("origin") and latest["origin"] == _origin(url):
            p = os.path.join(WEBMAPS, latest["slug"] + ".json")
            if os.path.isfile(p):
                candidates.append((p, "同站点最近一次快照（页面跳转过，编号可能已重排）"))
    except Exception:
        pass
    for p, why in candidates:
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("items"):
                return d, why
        except Exception:
            continue
    return None, None


def _origin(url):
    try:
        parts = url.split("/")
        return "/".join(parts[:3]) if url.startswith("http") else (url or "")
    except Exception:
        return url or ""


# ---------- 编号 ----------

def number_items(items):
    """编号规则和桌面 map.py 一致：从上到下、同一行从左到右（top//12, left）
    折叠线以下的元素也在编号里（排在后面），点它们时会自动先滚过去。"""
    items = sorted(items, key=lambda it: (it["y"] // 12, it["x"]))
    out = []
    for i, it in enumerate(items, 1):
        it = dict(it)
        it["ref"] = i
        it["uid"] = _cdp.uid_of(it)
        out.append(it)
    return out


def find_by_uid(items, uid):
    for it in items:
        if it.get("uid") == uid:
            return it
    return None


# ---------- 会话 ----------

def _session(args):
    """连上实例和标签页。返回 (cdp, tab_info)

    v1.4.4 起走 ensure_browser：实例被回收（上一条命令结束时被连带清掉）就
    **自动重新拉起**，而不是直接报「没有在跑的浏览器实例」。代价是页面回到
    about:blank —— 所以重建时会明说一句，不会假装页面还在。
    """
    port = args.port or _cdp.find_port()
    rebuilt = False
    if not port:
        info = _cdp.ensure_browser(browser=getattr(args, "browser", "edge"),
                                   port=args.port,
                                   exe=getattr(args, "exe", None))
        port = info["port"]
        rebuilt = True
        print("（原本没有可用的实例，已自动拉起浏览器，端口 %d）" % port)
    tabs = _cdp.targets(port)
    if not tabs:
        raise _cdp.CDPError("实例里没有可操作的标签页。用 web.py open 开一个。")
    n = args.tab if args.tab is not None else 0
    if n >= len(tabs) or n < 0:
        raise _cdp.CDPError(
            "没有 #%d 号标签页（有效范围 #0 到 #%d）。用 web.py list 看。" % (n, len(tabs) - 1))
    if rebuilt:
        print("  注意：新实例的页面是空白的，之前打开的网址需要重新 open 一次。")
    return _cdp.CDP(port, tabs[n]["ws"]), tabs[n]


def _gate(action, target, args, extra=""):
    """网页动作过闸门。app 固定标成浏览器 —— 黑名单/白名单按 exe 判定在这里不适用，
    风险全在「动作 + 目标词」上。"""
    v = guard.verdict(action, target=target, app="浏览器网页", exe="",
                      extra=extra)
    yes = getattr(args, "yes", None)
    if v["decision"] == "confirm" and yes:
        print("（已带用户确认：%s）" % yes)
        return True, OK
    if v["decision"] == "allow":
        return True, OK
    label = {"confirm": "需要你确认", "deny": "被权限层拦住"}[v["decision"]]
    print("⛔ %s：%s" % (label, v["reason"]))
    print("   目标页：%s" % target[:100])
    if v["decision"] == "confirm":
        print("   确认要做的话，带上 --yes \"用户同意的原话\" 再来一次。")
        return False, NEED_CONFIRM
    return False, DENIED


# ---------- 各动作 ----------

def cmd_list(args):
    port = args.port or _cdp.find_port()
    if not port:
        print("没有在跑的浏览器实例。开一个：python web.py open --url \"…\"")
        return NOT_FOUND
    tabs = _cdp.targets(port)
    if not tabs:
        print("实例（端口 %d）里没有标签页。" % port)
        return NOT_FOUND
    print("端口 %d，共 %d 个标签页：" % (port, len(tabs)))
    for t in tabs:
        print("  #%d  %s" % (t["index"], t["title"] or "（无标题）"))
        print("       %s" % t["url"][:100])
    return OK


def cmd_open(args):
    info = _cdp.ensure_browser(browser=args.browser, port=args.port, exe=args.exe)
    port = info["port"]
    print("浏览器实例%s（端口 %d，profile 在 %s）"
          % ("新启动" if info["fresh"] else "本来就在跑", port,
             _cdp.PROFILE))
    if info.get("keeper"):
        print("  已有守护进程持有这个实例，后续命令不会被进程回收打断。")
    tabs = _cdp.targets(port)
    tab = _cdp.CDP(port, tabs[-1]["ws"])       # 新起的实例里 about:blank 在最后
    try:
        tab.navigate(args.url)
        time.sleep(args.settle)
        meta = json.loads(tab.meta() or "{}")
        print("已打开：%s" % (meta.get("title") or args.url))
        print("  标签页编号 #%d（共 %d 个）—— 后续动作带 --tab %d"
              % (len(tabs) - 1, len(tabs), len(tabs) - 1))
        if info["fresh"]:
            print("  提示：这是独立实例，第一次用它要先在里面登录一次目标平台，"
                  "登录态会留在这个实例的 profile 里。")
    finally:
        tab.close()
    guard.audit({"action": "web.open", "target": args.url[:120], "decision": "executed"})
    return OK


def cmd_map(args):
    tab, tinfo = _session(args)
    try:
        items = tab.elements()
        try:
            meta = json.loads(tab.meta() or "{}")
            vw, vh = (int(v) for v in (tab.eval_js(
                "JSON.stringify([innerWidth, innerHeight])") or "[0,0]"
                .strip("[]").split(",")))
        except Exception:
            meta = {"url": tinfo["url"], "title": tinfo["title"]}
            vw = vh = 0
    finally:
        tab.close()
    if not items:
        print("这个页面没收集到可交互元素。可能是个空白页 / 纯图形页 —— 用 shot 看一眼。")
        return NOT_FOUND
    numbered = number_items(items)
    slug, meta = save_snapshot(meta, numbered)
    print("「%s」上编到 %d 个号（%s）：" % ((meta.get("title") or tinfo["title"])[:40],
                                       len(numbered), slug))
    for it in numbered:
        mark = "✎" if it.get("editable") else " "
        off = " ↓" if (vh and it["y"] > vh) else ""
        print("  #%3d %-9s %s %s%s" % (it["ref"], it["type"], mark,
                                       it["name"] or ("(%d×%d)" % (it["w"], it["h"])), off))
    if any(it["y"] > vh for it in numbered if vh):
        print("\n  ↓ = 在当前屏幕折叠线以下，点击时会自动滚过去。")
    print("\n点它：python web.py click --tab %d --ref N --verify" % args.tab)
    return OK


def cmd_shot(args):
    tab, tinfo = _session(args)
    try:
        png = tab.screenshot_png()
    finally:
        tab.close()
    if len(png) < 2000:
        print("截图异常地小（%d 字节）—— 后台标签页经常渲染不出来。" % len(png))
        print("  先 python web.py front --tab %d 把它置顶，再重新 shot。" % args.tab)
        return ERR
    import look
    path = look.save_shot_png(png, "web-tab%d" % args.tab)
    print(path)
    return OK


def cmd_front(args):
    tab, _t = _session(args)
    try:
        tab.front()
    finally:
        tab.close()
    print("标签页 #%d 已置顶（只在这个浏览器实例内，不抢系统前台）" % args.tab)
    return OK


def _resolve_ref(tab, args, action):
    """编号 → 元素。和桌面 resolve_ref 一个思路：复查，查不到拒绝"""
    meta = json.loads(tab.meta() or "{}")
    url = meta.get("url") or t_url(tab)
    snap, why = load_snapshot(url)
    if snap is None:
        return None, ("还没给这个页面编过号。先跑：\n"
                      "  python web.py map --tab %d" % args.tab)
    live = tab.elements()
    numbered = number_items(live)
    # 编号在快照里 → uid；先拿快照里那个 ref 对应的 uid
    entry = next((it for it in snap["items"] if it["ref"] == args.ref), None)
    if entry is None:
        n = len(snap["items"])
        return None, ("快照里没有 #%d（有效范围 #1–#%d，快照来自 %s）。\n"
                      "  页面跳转过的话重新 map 一次：python web.py map --tab %d"
                      % (args.ref, n, snap.get("ts"), args.tab))
    hit = find_by_uid(numbered, entry["uid"])
    if hit is None:
        return None, ("编号 #%d 当时是 %s「%s」，但现在的页面里已经找不到了。\n"
                      "  我不会在「差不多的位置」点一下 —— 网页元素挪动/重绘很常见，"
                      "错点的代价可能是一次误发布。\n"
                      "  重新编号：python web.py map --tab %d"
                      % (args.ref, entry.get("type"), entry.get("name") or "-", args.tab))
    if why.startswith("同站点"):
        print("（提醒：%s）" % why)
    return hit, None


def t_url(tab):
    try:
        return json.loads(tab.meta() or "{}").get("url") or ""
    except Exception:
        return ""


def _fresh_center(tab, item):
    """把目标滚进视口，再按指纹取它**现在**的中心坐标
    返回新的 item dict；元素没了返回 None（调用方拒绝执行）。
    编号快照里的坐标经常是旧的 —— 页面是活的，动手前必须重取。"""
    pos = tab.scroll_to(item["sk"])
    time.sleep(0.35)
    if pos is None:
        return None
    fresh = find_by_uid(number_items(tab.elements()), item["uid"])
    return fresh or dict(item, x=pos["x"], y=pos["y"])


def cmd_click(args):
    tab, tinfo = _session(args)
    try:
        meta = json.loads(tab.meta() or "{}")
        url = meta.get("url") or ""

        item, why = _resolve_ref(tab, args, "click")
        if item is None:
            print(why)
            return NOT_FOUND
        label = "%s「%s」" % (item["type"], item["name"] or "-")

        # 闸门必须在**拿到元素名之后**再过 —— 危险词多半长在按钮文字上，
        # 只看 URL 的话「发布文章」「清空草稿」这类按钮就全漏过去了。
        ok, code = _gate("click", "%s %s" % (url, label), args)
        if not ok:
            guard.audit({"action": "web.click", "target": label[:120], "decision": "blocked"})
            return code

        if args.dry_run:
            print("[演练] 会点 #%d → %s。没有真的点。" % (args.ref, label))
            return OK

        before = set((it["type"], it["name"]) for it in tab.elements()) if args.verify else None
        item = _fresh_center(tab, item)
        if item is None:
            print("#%d 的元素滚进视口后找不到了 —— 页面刚变过。重新 map：python web.py map --tab %d"
                  % (args.ref, args.tab))
            return NOT_FOUND
        tab.click_at(item["x"], item["y"])
        time.sleep(args.settle)
        print("已点击 #%d → %s" % (args.ref, label))

        if args.verify:
            after = tab.elements()
            added = set((it["type"], it["name"]) for it in after) - before
            gone = before - set((it["type"], it["name"]) for it in after)
            meta2 = json.loads(tab.meta() or "{}")
            if meta2.get("url") != url:
                print("  核对：页面跳转了 → %s" % (meta2.get("url") or "")[:90])
            elif (meta2.get("title") or "") != (meta.get("title") or ""):
                print("  核对：标题从「%s」变成「%s」"
                      % ((meta.get("title") or "")[:40], (meta2.get("title") or "")[:40]))
            elif added or gone:
                for a in list(added)[:5]:
                    print("  核对：+ %s「%s」" % a)
                for g in list(gone)[:5]:
                    print("  核对：- %s「%s」" % g)
            else:
                print("  核对：页面没有可见变化（可能弹出的是新窗口/新标签页，用 list 看看）")
        guard.audit({"action": "web.click", "target": label[:120],
                     "decision": "executed", "page": url[:100]})
        return OK
    finally:
        tab.close()


def cmd_type(args):
    tab, tinfo = _session(args)
    try:
        meta = json.loads(tab.meta() or "{}")
        item, why = _resolve_ref(tab, args, "type")
        if item is None:
            print(why)
            return NOT_FOUND
        if not item.get("editable"):
            print("#%d 不是输入框（是 %s「%s」）。输入框在 map 输出里带 ✎ 标记。"
                  % (args.ref, item["type"], item["name"] or "-"))
            return NOT_FOUND

        # 和 click 一样：闸门要在拿到元素名之后过（输入框的名字也可能带敏感词）
        label = "%s「%s」" % (item["type"], item["name"] or "-")
        ok, code = _gate("type", "%s %s" % (meta.get("url") or "", label),
                         args, extra=args.text[:60])
        if not ok:
            guard.audit({"action": "web.type", "target": label[:120], "decision": "blocked"})
            return code
        if args.dry_run:
            print("[演练] 会往 %s 输入 %d 个字。没有真的输入。" % (label, len(args.text)))
            return OK

        item = _fresh_center(tab, item)
        if item is None:
            print("#%d 的输入框滚进视口后找不到了 —— 页面刚变过。重新 map：python web.py map --tab %d"
                  % (args.ref, args.tab))
            return NOT_FOUND
        tab.click_at(item["x"], item["y"])     # 先点进去拿到焦点
        time.sleep(0.3)
        if args.clear:
            tab.press_combo("ctrl+a")
            time.sleep(0.1)
            tab.press_key("Delete")
            time.sleep(0.1)
        tab.insert_text(args.text)
        time.sleep(args.settle)
        print("已输入 %d 个字到 %s" % (len(args.text), label))

        if args.verify:
            got = tab.eval_js(
                "(document.activeElement && (document.activeElement.value || "
                "document.activeElement.innerText) || '')")
            if isinstance(got, str) and got.strip() and args.text.strip() in got:
                print("  核对：✅ 内容已进去（框里现有 %d 个字）" % len(got))
            elif isinstance(got, str) and got.strip():
                print("  核对：⚠️ 框里是「%s…」，没读到刚输入的内容" % got[:30])
                return ERR
            else:
                print("  核对：读不回输入框内容，请用 shot 确认")
        guard.audit({"action": "web.type", "target": label[:120], "decision": "executed",
                     "len": len(args.text)})
        return OK
    finally:
        tab.close()


def cmd_key(args):
    tab, _t = _session(args)
    try:
        meta = json.loads(tab.meta() or "{}")
        ok, code = _gate("key", args.press, args, extra=meta.get("url") or "")
        if not ok:
            return code
        if args.dry_run:
            print("[演练] 会按 %s。没有真的按。" % args.press)
            return OK
        tab.press_combo(args.press)
        time.sleep(args.settle)
        print("已按键 %s" % args.press)
        guard.audit({"action": "web.key", "target": args.press, "decision": "executed"})
        return OK
    finally:
        tab.close()


def cmd_close(args):
    port = args.port or _cdp.find_port()
    if not port:
        print("没有在跑的实例。")
        return NOT_FOUND
    tabs = _cdp.targets(port)
    if args.tab is None:
        print("关闭整个实例要用系统的窗口关闭（或杀进程）；这里只关单个标签页，"
              "用 --tab N 指定。")
        return NEED_CONFIRM
    if args.tab >= len(tabs):
        print("没有 #%d 号标签页。用 web.py list 看。" % args.tab)
        return NOT_FOUND
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    conn.request("GET", "/json/close/%s" % tabs[args.tab]["id"])
    conn.getresponse().read()
    conn.close()
    print("已关闭标签页 #%d「%s」" % (args.tab, tabs[args.tab]["title"][:40]))
    guard.audit({"action": "web.close", "target": tabs[args.tab]["url"][:120],
                 "decision": "executed"})
    return OK


def cmd_down(args):
    """收工：停掉守护进程，并把实例里的标签页全关掉（浏览器随之退出）

    守护进程会常驻最多 8 小时（默认），这段时间里它一直替你持有浏览器。
    不想让它占着资源就显式收工。
    """
    stopped = _cdp.stop_keeper()
    print("守护进程：%s" % ("已停止" if stopped else "本来就没在跑"))
    port = args.port or _cdp.find_port()
    if not port:
        print("没有在跑的浏览器实例。")
        return OK
    tabs = _cdp.targets(port)
    import http.client
    closed = 0
    for t in tabs:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn.request("GET", "/json/close/%s" % t["id"])
            conn.getresponse().read()
            conn.close()
            closed += 1
        except Exception:
            pass
    print("关掉 %d 个标签页。" % closed)

    time.sleep(1.0)
    if _cdp._alive(port):
        # 页面关光了但浏览器还没退 —— 直接让它自己关。实测 Edge 关完最后一个页面
        # 还可能留在后台（同步/后台模式），端口一直通着，用户以为收工了其实窗口还在。
        ver = _cdp._http_json(port, "/json/version") or {}
        ws = ver.get("webSocketDebuggerUrl")
        if ws:
            try:
                c = _cdp.CDP(port, ws)
                try:
                    c.call("Browser.close", timeout=5)
                finally:
                    c.close()
            except Exception:
                pass
        time.sleep(1.5)
    print("实例状态：%s" % ("已退出"
                        if not _cdp._alive(port)
                        else "还在（后台模式拦着，手动关窗口即可）"))
    guard.audit({"action": "web.down", "target": "browser", "decision": "executed"})
    return OK


# ---------- 入口 ----------

def build_parser():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · 网页（浏览器层）")
    sub = ap.add_subparsers(dest="cmd")

    def common(p, settle=0.8):
        # 这些参数都放在**子命令**上，不放顶层 —— 放顶层的话必须写在子命令前面
        # （web.py --tab 1 click …），一写就错；而且 argparse 顶层和子层同名参数
        # 会互相覆盖默认值，统一放子层是唯一不踩坑的写法。
        p.add_argument("--tab", type=int, default=0, help="标签页编号，默认 #0")
        p.add_argument("--port", type=int, help="CDP 端口（默认自动找）")
        p.add_argument("--yes", metavar="REASON", help="危险动作的确认语")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--settle", type=float, default=settle,
                       help="动作后等几秒，默认 %.1f" % settle)

    p = sub.add_parser("list", help="列出标签页")
    common(p)

    p = sub.add_parser("open", help="开新页（实例没起会自动起）")
    p.add_argument("--url", required=True)
    p.add_argument("--browser", choices=["edge", "chrome"], default="edge")
    p.add_argument("--exe", help="浏览器可执行文件路径（自动找不到时用）")
    common(p, settle=1.5)

    p = sub.add_parser("map", help="给页面可点元素编号")
    common(p)

    p = sub.add_parser("shot", help="截图")
    common(p)

    p = sub.add_parser("front", help="把标签页置顶（后台页截图全白时用）")
    common(p)

    p = sub.add_parser("click", help="按编号点")
    p.add_argument("--ref", type=int, required=True)
    p.add_argument("--verify", action="store_true",
                   help="点完对比页面元素 / 标题 / URL 的变化")
    common(p)

    p = sub.add_parser("type", help="往编号输入框输入")
    p.add_argument("--ref", type=int, required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--clear", action="store_true", help="输入前先清空原内容")
    p.add_argument("--verify", action="store_true")
    common(p)

    p = sub.add_parser("key", help="按键（enter / tab / esc / ctrl+a …）")
    p.add_argument("--press", required=True)
    common(p)

    p = sub.add_parser("close", help="关标签页")
    # 不走 common()：close 的 --tab 允许缺省（不给 = 只提示，不关任何东西），
    # 而 common 里的 --tab 有默认值 0，会把"没给"和"#0"混成一件事。
    p.add_argument("--tab", type=int)
    p.add_argument("--port", type=int)

    p = sub.add_parser("down", help="收工：停守护进程 + 关掉所有标签页")
    p.add_argument("--port", type=int)

    return ap


HANDLERS = {"list": cmd_list, "open": cmd_open, "map": cmd_map, "shot": cmd_shot,
            "front": cmd_front, "click": cmd_click, "type": cmd_type,
            "key": cmd_key, "close": cmd_close, "down": cmd_down}


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        return OK

    if stopped() and args.cmd not in ("list", "down"):
        print("⛔ 紧急停止生效中（%s 存在）。" % stop_file())
        print("   所有动作已被挡下。确认要恢复，跑：python stop.py off")
        return STOPPED

    try:
        code = HANDLERS[args.cmd](args)
    except _cdp.CDPError as e:
        print("浏览器操作失败：%s" % e)
        code = ERR
    sys.exit(code or OK)      # 🔴 退出码必须真交出去 —— 调用方靠它区分「没找到 / 被拦 / 停止」


if __name__ == "__main__":
    sys.exit(main())      # main() 可能走 return（停止/无命令），退出码必须接住
