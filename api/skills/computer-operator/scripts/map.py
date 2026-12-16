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

"""感知层：给窗口里的东西编号，让「点哪个」不再靠猜坐标

为什么要编号，而不是直接给坐标：
  · 坐标是**图像信息**。模型盯着 "625,1552" 这四个数字，只能靠感觉判断它对不对，
    而且窗口一动、滚一下，这个数就废了。
  · 编号是**符号信息**。「点 #7」模型能直接引用、能核对、能在回复里说清楚。
    它不需要知道 #7 在哪 —— 位置由脚本负责查，而且每次动作前都重查一遍。

  实测依据：新版记事本里「selftest.txt. 已修改。」这个 TabItem 同时存在 3 个。
  按名字找必然歧义（find_control 只能挑面积最小的，等于瞎猜）；
  编号之后它们是 #5 #7 #9，各有各的位置，没有歧义。

编号规则：
  · 按「从上到下、从左到右」排，模型看图时编号和阅读顺序一致
  · 同一份快照里 #N 是稳定的
  · 跨快照不保证稳定 —— 所以 act.py 拿到 --ref 后会**按 uid 重新查一遍**，
    查到用最新位置（窗口动过也点得准），查不到直接拒绝

每个控件记两样东西：
  uid   控件指纹（父链 + 兄弟序号 + 类型 + 名称）。跨会话稳定，用来追踪"还是不是它"
  ref   编号。只在这份快照里有效，用来给人/模型指路

用法：
  python map.py --window "记事本"                 看编号清单
  python map.py --window "记事本" --shot          存一张叠了编号框的截图
  python map.py --window "记事本" --diff          和上一份快照比，看什么变了
  python map.py                                   只看窗口清单
"""

import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win  # noqa: E402

HOME = os.path.join(os.path.expanduser("~"), ".workbuddy", "desktop-operator")
MAPS = os.path.join(HOME, "maps")
HISTORY = os.path.join(MAPS, "history")

# 这些类型天生是"能点的"，即使一个 Pattern 都探测不到也要编号 ——
# 因为它们常常是禁用状态（灰按钮），而"现在有个灰的保存按钮"正是要告诉用户的事。
REFWORTHY_TYPES = (
    "Button", "Edit", "MenuItem", "TabItem", "ListItem", "TreeItem",
    "Hyperlink", "CheckBox", "RadioButton", "ComboBox", "SplitButton",
    "Slider", "Spinner", "Document", "Thumb",
)

# 语义接口：有这些的控件，可以用「直接告诉它该干什么」的方式操作，
# 完全不用移动鼠标。顺序代表优先级 —— 越靠前越"干净"。
PATTERN_ORDER = [
    ("Invoke", "GetInvokePattern"),             # 按钮：按下去
    ("SelectionItem", "GetSelectionItemPattern"),  # 标签/列表项：选中它
    ("Toggle", "GetTogglePattern"),             # 勾选框：切换
    ("ExpandCollapse", "GetExpandCollapsePattern"),  # 菜单/折叠组：展开收起
    ("Value", "GetValuePattern"),               # 输入框：直接写值
    ("ScrollItem", "GetScrollItemPattern"),     # 滚动区里的项：滚到它
    ("Text", "GetTextPattern"),                 # 文档：读文字
    ("LegacyIAccessible", "GetLegacyIAccessiblePattern"),  # 老程序兜底
]

# 洋红。挑这个色是因为界面里几乎没有它，叠上去不会跟内容糊在一起。
MAGENTA = (255, 0, 255)


def _fn(c, attr, default=None):
    try:
        v = getattr(c, attr)
        return default if v is None else v
    except Exception:
        return default


def _name(c):
    try:
        return (c.Name or "").strip()
    except Exception:
        return ""


def _short_type(c):
    try:
        return (c.ControlTypeName or "").replace("Control", "")
    except Exception:
        return ""


def _rect(c):
    r = c.BoundingRectangle
    return {"left": r.left, "top": r.top,
            "right": r.right, "bottom": r.bottom,
            "w": r.right - r.left, "h": r.bottom - r.top}


def _patterns(c):
    """这个控件支持哪些语义动作。返回名字列表，按 PATTERN_ORDER 的顺序"""
    have = []
    for label, getter in PATTERN_ORDER:
        try:
            p = getattr(c, getter)()
            if p:
                have.append(label)
        except Exception:
            pass
    return have


def _state(c):
    """读这个控件现在的状态。diff 就是拿它前后对比"""
    st = {"enabled": bool(_fn(c, "IsEnabled", True))}
    if not st["enabled"]:
        return st
    try:
        p = c.GetTogglePattern()
        if p:
            st["checked"] = {0: "off", 1: "on", 2: "mixed"}.get(p.ToggleState)
    except Exception:
        pass
    try:
        p = c.GetSelectionItemPattern()
        if p:
            st["selected"] = bool(p.IsSelected)
    except Exception:
        pass
    try:
        p = c.GetExpandCollapsePattern()
        if p:
            st["expanded"] = {0: "collapsed", 1: "expanded",
                              2: "partially"}.get(p.ExpandCollapseState)
    except Exception:
        pass
    try:
        p = c.GetValuePattern()
        if p:
            v = p.Value
            if v is not None:
                st["value"] = v[:400]
                st["value_len"] = len(v)
    except Exception:
        pass
    try:
        st["focused"] = bool(c.HasKeyboardFocus)
    except Exception:
        pass
    return st


def _rid(c):
    try:
        return tuple(c.GetRuntimeId())
    except Exception:
        return None


def _sibling_index(c, parent, rid):
    """自己在父的孩子里排第几。没有它，同类型同名的兄弟会算出同一个 uid"""
    if parent is None or rid is None:
        return 0
    try:
        for i, sib in enumerate(parent.GetChildren()):
            try:
                if tuple(sib.GetRuntimeId()) == rid:
                    return i
            except Exception:
                continue
    except Exception:
        pass
    return 0


def uid_of(c, cache):
    """控件指纹。递归算父链，同一趟遍历里每个节点只算一次

    为什么不直接用 UIA 的 RuntimeId：它只在目标进程这一次运行期内有效。
    用户过十分钟回来跑 diff，那个 id 就全变了。父链指纹没这个问题。
    """
    rid = _rid(c)
    if rid is not None and rid in cache:
        return cache[rid]

    typ, nm = _short_type(c), _name(c)
    parent = _fn(c, "GetParentControl")
    if parent is None:
        u = "root/%s:%s" % (typ, nm)
    else:
        puid = uid_of(parent, cache)
        idx = _sibling_index(c, parent, rid)
        u = "%s/%d|%s:%s" % (puid, idx, typ, nm)

    digest = hashlib.sha1(u.encode("utf-8")).hexdigest()[:12]
    if rid is not None:
        cache[rid] = digest
    return digest


def _partly_visible(r, wr, tol=2):
    """至少有一部分露在窗口里。滚动区里滚出去的项不算"""
    if not wr:
        return True
    return not (r["left"] >= wr["left"] + wr["w"] - tol
                or r["right"] <= wr["left"] + tol
                or r["top"] >= wr["top"] + wr["h"] - tol
                or r["bottom"] <= wr["top"] + tol)


def collect(win, depth=8, limit=150, wr=None):
    """扫一遍窗口，返回带编号的控件清单"""
    a = _win.uia()
    cache = {}
    items = []
    raw = []
    for c, d in a.WalkControl(win, maxDepth=depth):
        try:
            r = _rect(c)
            if r["w"] <= 2 or r["h"] <= 2:
                continue
            if not _partly_visible(r, wr):
                continue
            tn, nm = _short_type(c), _name(c)
            pats = _patterns(c)
            refworthy = any(k in tn for k in REFWORTHY_TYPES) or bool(pats)
            if not refworthy:
                continue
            if not nm and not pats:
                continue
            raw.append((c, d, tn, nm, pats, r))
        except Exception:
            continue

    # 排序：先上后下、先左后右。模型看图时编号顺序 = 阅读顺序。
    raw.sort(key=lambda t: (t[5]["top"] // 12, t[5]["left"]))

    for i, (c, d, tn, nm, pats, r) in enumerate(raw[:limit], start=1):
        items.append({
            "ref": i,
            "uid": uid_of(c, cache),
            "type": tn,
            "name": nm,
            "depth": d,
            "rect": [r["left"], r["top"], r["w"], r["h"]],
            "center": [r["left"] + r["w"] // 2, r["top"] + r["h"] // 2],
            "patterns": pats,
            "state": _state(c),
        })
    return items


# ---------- 编号框标注 ----------

def _label_box(draw, label, font, pad_x=9, pad_y=7):
    """量一个编号牌要多宽多高。量不准的话牌会盖住隔壁控件"""
    try:
        b = draw.textbbox((0, 0), label, font=font)
        return (b[2] - b[0]) + pad_x, (b[3] - b[1]) + pad_y
    except Exception:
        return 7 * len(label) + pad_x, 22 + pad_y


def _pick_label_pos(x1, y1, x2, y2, tw, th, W, H, taken):
    """给编号牌挑个位置：先在框外四个角试，都没地方就退回框内

    为什么非要挑：控件挨得密的时候（列表项、工具栏），牌全都贴在框外左上角
    会一层层叠上去，#10 盖住「禁用按钮」、#13 盖住「在这里打字」——
    本来是想让人看清楚"这是第几个"，结果把控件本身遮掉了，正好办反。

    评分规则：越界扣得最狠（牌跑出画面就彻底没用），重叠次之，
    最后比"离自己的框近不近"。
    第三条不能省：只按重叠评分的话，一个被挤住的牌会为了躲开邻居
    跑到屏幕另一头 —— 看的人得拿尺子量它到底标的是哪个控件，
    那这个编号就白编了。三级权重拉开量级，保证优先级不被面积数值淹没。
    """
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    cands = [
        (x1, y1 - th),                  # 框外左上（默认，最不挡内容）
        (x2 - tw, y1 - th),             # 框外右上
        (x1, y2),                       # 框外左下
        (x2 - tw, y2),                  # 框外右下
        (x1, max(y1, y1 + (y2 - y1 - th) // 2)),     # 框内左侧居中
        (x2 - tw, max(y1, y1 + (y2 - y1 - th) // 2)),  # 框内右侧居中
        (x1, y1),                       # 框内左上（最挡内容，垫底）
    ]
    best, best_score = cands[0], None
    for lx, ly in cands:
        lx = max(0, min(lx, W - tw))
        ly = max(0, min(ly, H - th))
        out = 0
        if x1 < 0:
            out += -x1
        if ly < 0:
            out += -ly
        if lx + tw > W:
            out += lx + tw - W
        if ly + th > H:
            out += ly + th - H
        ov = 0
        for a, b, c, d in taken:
            ix = min(lx + tw, c) - max(lx, a)
            iy = min(ly + th, d) - max(ly, b)
            if ix > 0 and iy > 0:
                ov += ix * iy
        dist = abs(lx + tw / 2.0 - cx) + abs(ly + th / 2.0 - cy)
        score = out * 1000000 + ov * 100 + dist
        if best_score is None or score < best_score:
            best, best_score = (lx, ly), score
    return best


def annotate_refs(img, items, origin=(0, 0), width=2, label_size=17):
    """把编号叠在截图上：每个控件一个洋红框，框角上挂一个编号牌

    和 look.py 的坐标网格是两回事 ——
      网格解决的是「**(x,y) 在哪**」（给要自己算坐标的场合用）
      编号框解决的是「**这是第几个**」（给按编号操作的场合用）

    框线画在不透明层（细线不能透，透了就糊了）；编号牌画在半透明层，
    稍微透出底下的内容 —— 万一还是压到了什么，也还能看出个大概。
    """
    from PIL import Image, ImageDraw, ImageFont
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=label_size)
    except Exception:
        font = None
    ox, oy = origin
    W, H = img.size

    # 先把框线全部画完，避免后画的牌盖住先画的框
    placed = []
    for it in items:
        x, y, w, h = it["rect"]
        x1, y1 = x - ox, y - oy
        x2, y2 = x1 + w, y1 + h
        if x2 < 0 or y2 < 0 or x1 > W or y1 > H:
            continue
        d.rectangle([x1, y1, x2, y2], outline=MAGENTA, width=width)
        placed.append((it, x1, y1, x2, y2))

    if not placed:
        return img

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    taken = []
    for it, x1, y1, x2, y2 in placed:
        label = "#%d" % it["ref"]
        tw, th = _label_box(od, label, font)
        lx, ly = _pick_label_pos(x1, y1, x2, y2, tw, th, W, H, taken)
        taken.append((lx, ly, lx + tw, ly + th))
        od.rectangle([lx, ly, lx + tw, ly + th], fill=(255, 255, 255, 232),
                     outline=MAGENTA, width=2)
        od.text((lx + 5, ly + 3), label, fill=MAGENTA + (255,), font=font)

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def ref_shots_dir():
    return os.path.join(HOME, "shots")


def save_shot(img, tag, jpeg=False):
    """存截图。--jpg 时用 4:4:4 无色度子采样 —— 编号框是细线，
    一旦被 4:2:0 抽样糊掉，模型就看不清框到哪了。"""
    os.makedirs(ref_shots_dir(), exist_ok=True)
    safe = "".join(ch for ch in tag if ch.isalnum() or ch in "-_")[:22] or "screen"
    stamp = time.strftime("%H%M%S")
    if jpeg:
        path = os.path.join(ref_shots_dir(), "%s_%s.jpg" % (stamp, safe))
        img.convert("RGB").save(path, quality=90, subsampling=0)
    else:
        path = os.path.join(ref_shots_dir(), "%s_%s.png" % (stamp, safe))
        img.save(path)
    return path


# ---------- 快照存档 ----------

def slug(text):
    keep = []
    for ch in (text or ""):
        if ch.isalnum() or ch in "-_":
            keep.append(ch)
        elif ch in " .·。、（）()[]【】":
            keep.append("-")
    s = "".join(keep).strip("-")
    while "--" in s:
        s = s.replace("--", "-")
    return (s[:40] or "window")


def map_path(key):
    return os.path.join(MAPS, "%s.json" % key)


def save_map(key, info, items, keep_history=True):
    os.makedirs(MAPS, exist_ok=True)
    snap = {"version": 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "window": info, "items": items}
    path = map_path(key)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    if keep_history:
        os.makedirs(HISTORY, exist_ok=True)
        hp = os.path.join(HISTORY, "%s_%s.json" % (key, time.strftime("%Y%m%d-%H%M%S")))
        try:
            with open(hp, "w", encoding="utf-8") as f:
                json.dump(snap, f, ensure_ascii=False, indent=1)
            _trim_history(key, keep=12)
        except Exception:
            pass
    return path


def _trim_history(key, keep=12):
    try:
        files = sorted(f for f in os.listdir(HISTORY)
                       if f.startswith(key + "_") and f.endswith(".json"))
        for f in files[:-keep]:
            os.remove(os.path.join(HISTORY, f))
    except Exception:
        pass


def load_map(key):
    for p in (map_path(key),):
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
    return None


def find_ref(key, ref):
    """按编号取一个条目。找不到返回 None

    act.py 用这个来落实「无效编号直接拒绝」—— 不猜、不就近匹配、不退化到坐标。
    编号对不上就是"你手上这份快照和现在看到的不是一回事"，必须让用户重看一眼。
    """
    snap = load_map(key)
    if not snap:
        return None, None
    for it in snap.get("items", []):
        if it.get("ref") == ref:
            return it, snap
    return None, snap


# ---------- 对比 ----------

def _by_uid(items):
    return {it["uid"]: it for it in items}


def _near(p, q, tol=12):
    return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol


def diff(old_items, new_items):
    """对比两份快照，用大白话列出变化

    这是"动作到底生效没有"的唯一可靠答案。
    只看"某个文字出现了没有"是会骗人的：输入框里本来就有那行字时，
    你敲进去它会原样显示，看着像成功，其实一个字都没进去。
    """
    o, n = _by_uid(old_items), _by_uid(new_items)
    old_ref = {it["uid"]: it["ref"] for it in old_items}

    changes = []
    added, gone = [], []
    for uid, it in n.items():
        if uid not in o:
            added.append(it)
            continue
        a, b = o[uid]["state"], it["state"]
        # 编号一律用**动作前那份**的。用户是在那张图/那个列表上看到编号的，
        # 报告里换成新编号（内容一变编号就会重排）会让人对不上号：
        # "我点的是 #12，怎么告我说 #13 变了？"
        r = old_ref.get(uid, it["ref"])
        if a.get("enabled") != b.get("enabled"):
            changes.append(("state", "#%d %s「%s」 %s → %s"
                            % (r, it["type"], it["name"],
                               "可用" if a.get("enabled") else "禁用",
                               "可用" if b.get("enabled") else "禁用")))
        if a.get("checked") != b.get("checked") and "checked" in b:
            changes.append(("state", "#%d %s「%s」 勾选 %s → %s"
                            % (r, it["type"], it["name"],
                               a.get("checked") or "off", b.get("checked"))))
        if a.get("selected") != b.get("selected") and "selected" in b:
            changes.append(("state", "#%d %s「%s」 选中 %s → %s"
                            % (r, it["type"], it["name"],
                               a.get("selected"), b.get("selected"))))
        if a.get("expanded") != b.get("expanded") and "expanded" in b:
            changes.append(("state", "#%d %s「%s」 展开状态 %s → %s"
                            % (r, it["type"], it["name"],
                               a.get("expanded"), b.get("expanded"))))
        if a.get("value_len") != b.get("value_len") or a.get("value") != b.get("value"):
            changes.append(("value", "#%d %s「%s」 内容 %d → %d 个字"
                            % (r, it["type"], it["name"],
                               a.get("value_len") or 0, b.get("value_len") or 0)))

    for uid, it in o.items():
        if uid not in n:
            gone.append(it)

    # 配对：同一位置、同一类型的一"消失"一"出现"，其实是同一个控件换了文字。
    # 控件指纹里含名称，所以只要标签文字一变 uid 就变 —— 不配对的话，
    # 点个按钮会让报告变成"消失了 [靶子就绪] + 出现了 [普通按钮被点了]"，
    # 看着像两个控件换了一个，实际只是那行字变了。
    for a in list(added):
        for g in list(gone):
            if a["type"] == g["type"] and _near(a["center"], g["center"]):
                changes.append(("text", "#%d %s 「%s」→「%s」"
                                % (g["ref"], g["type"],
                                   (g["name"] or "-")[:24],
                                   (a["name"] or "-")[:24])))
                added.remove(a)
                gone.remove(g)
                break

    for it in added:
        changes.append(("added", "#%d %s「%s」"
                        % (it["ref"], it["type"], it["name"])))
    for it in gone:
        changes.append(("gone", "#%d %s「%s」"
                        % (old_ref[it["uid"]], it["type"], it["name"])))

    # 位置变化单独统计 —— 窗口被移动/滚动会一次影响一大片，混在逐条里看不出重点
    moved = 0
    for uid, it in n.items():
        if uid in o:
            ax, ay = o[uid]["center"]
            bx, by = it["center"]
            if abs(ax - bx) > 3 or abs(ay - by) > 3:
                moved += 1
    if moved:
        changes.append(("moved", "%d 个控件位置变了（窗口动过或列表滚动过）" % moved))

    return changes


def render_diff(changes, old_ts=None, new_ts=None):
    if not changes:
        return "没有任何变化。"
    icon = {"added": "＋", "gone": "－", "state": "⟳", "value": "✎",
            "text": "✎", "moved": "↗"}
    lines = []
    for kind, text in changes:
        lines.append("  %s %s" % (icon.get(kind, "·"), text))
    head = "对比上一份快照"
    if old_ts and new_ts:
        head += "（%s → %s）" % (old_ts.split("T")[-1], new_ts.split("T")[-1])
    head += "，%d 处变化（编号以动作前那份为准）：" % len(changes)
    return head + "\n" + "\n".join(lines)


def recent_pair(key):
    """历史里最近两份快照，用于 --diff。返回 (旧, 新) 或 (None, 最新)"""
    try:
        files = sorted(f for f in os.listdir(HISTORY)
                       if f.startswith(key + "_") and f.endswith(".json"))
    except Exception:
        return None, None
    if not files:
        return None, None
    def rd(fn):
        with open(os.path.join(HISTORY, fn), "r", encoding="utf-8") as f:
            return json.load(f)
    if len(files) == 1:
        return None, rd(files[-1])
    return rd(files[-2]), rd(files[-1])


# ---------- 窗口定位 ----------

def window_key(win):
    return slug(_name(win))


def pick_window(args):
    """按 --window / --pid 找窗口。返回 (窗口控件, 报错信息)"""
    a = _win.uia()
    if args.pid:
        # 走 _win.find_window_by_pid（纯 Win32 枚举 + 按需转 UIA）。
        # 别自己 GetRootControl().GetChildren() 遍历 —— 那条路会被慢窗口
        # 拖住几十秒，而且会静默少返回窗口。
        w = _win.find_window_by_pid(args.pid)
        if w is None:
            return None, "没有进程号是 %d 的顶层窗口。" % args.pid
        return w, None
    if args.window:
        w = _win.find_window(name=args.window)
        if w is None:
            return None, "没找到标题含「%s」的窗口。先跑 python map.py 看窗口清单。" % args.window
        return w, None
    try:
        return a.GetForegroundControl(), None
    except Exception:
        return None, "拿不到前台窗口。"


def window_info(win):
    r = _rect(win)
    return {
        "title": _name(win),
        "pid": _fn(win, "ProcessId", 0),
        "class": _fn(win, "ClassName", ""),
        "handle": _fn(win, "NativeWindowHandle", 0),
        "rect": [r["left"], r["top"], r["w"], r["h"]],
    }


def state_text(st):
    if not st.get("enabled", True):
        return "禁用"
    bits = []
    if st.get("checked") == "on":
        bits.append("已勾选")
    if st.get("selected"):
        bits.append("已选中")
    if st.get("expanded") == "expanded":
        bits.append("已展开")
    if st.get("focused"):
        bits.append("有焦点")
    return "、".join(bits) if bits else "可用"


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser(
        add_help=True, description="桌面代操作 · 编号（感知层）")
    ap.add_argument("--window", metavar="TITLE", help="窗口标题片段")
    ap.add_argument("--pid", type=int, help="按进程号锁定窗口，比标题稳")
    ap.add_argument("--depth", type=int, default=8, help="控件树深度，默认 8")
    ap.add_argument("--limit", type=int, default=150, help="最多编号多少个，默认 150")
    ap.add_argument("--shot", action="store_true", help="存一张叠了编号框的截图")
    ap.add_argument("--jpg", action="store_true",
                    help="截图存 JPG（4:4:4 无色度抽样，细框不会糊）")
    ap.add_argument("--full", action="store_true", help="截全屏，而不是只截这个窗口")
    ap.add_argument("--diff", action="store_true", help="和上一份快照比，看什么变了")
    ap.add_argument("--no-save", action="store_true", help="只看，不存档")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    _win.setup_dpi()

    # 没给窗口 → 跟 look.py 一样先给窗口清单，别让用户卡在第一步
    if not args.window and not args.pid:
        wins = _win.list_windows()
        if args.json:
            _win.emit({"windows": wins}, True)
            return
        if not wins:
            print("没看到可操作的窗口。")
            return
        print("屏幕：%d×%d（DPI 缩放 %.2f×）"
              % (_win.screen_size()[0], _win.screen_size()[1], _win.dpi_scale()))
        print("现在屏幕上这些窗口，想看哪个的编号就往 --window 里塞它的标题片段：\n")
        rows = [[w["title"][:40], "%d,%d" % (w["rect"][0], w["rect"][1]),
                 "%d×%d" % (w["rect"][2], w["rect"][3])] for w in wins]
        print(_win.table(rows, ["窗口", "左上角", "尺寸"]))
        print("\n例：python map.py --window \"%s\" --shot" % wins[0]["title"][:12])
        return

    win, err = pick_window(args)
    if win is None:
        _win.die(err or "没找到窗口。")

    info = window_info(win)
    key = window_key(win)
    if not info["title"]:
        _win.die("拿到窗口了，但它没有标题，没法建索引。换用 --pid 指定。")

    r = win.BoundingRectangle
    wr = {"left": r.left, "top": r.top, "w": r.right - r.left, "h": r.bottom - r.top}

    items = collect(win, depth=args.depth, limit=args.limit, wr=wr)

    out = {"window": info, "dpi_scale": _win.dpi_scale(),
           "screen": list(_win.screen_size()), "items": items}

    # --- 和上一份比 ---
    changes, old_ts = None, None
    if args.diff:
        old, new = recent_pair(key)
        if old is None and new is not None:
            old, new = new, {"items": items, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if old is not None:
            old_ts = old.get("ts")
            changes = diff(old.get("items", []), items)
            out["diff"] = [{"kind": k, "text": t} for k, t in changes]

    # --- 截图 ---
    shot = None
    if args.shot:
        try:
            box = None if args.full else (r.left, r.top, r.right, r.bottom)
            img = _win.grab_region(box)
            origin = (box[0], box[1]) if box else (0, 0)
            img = annotate_refs(img, items, origin=origin)
            shot = save_shot(img, info["title"], jpeg=args.jpg)
            out["shot"] = shot
        except Exception as e:
            out["shot_error"] = repr(e)

    # --- 存档 ---
    saved = None
    if not args.no_save:
        saved = save_map(key, info, items)
        out["snapshot"] = saved

    if args.json:
        _win.emit(out, True)
        return

    print("窗口：%s" % info["title"])
    print("  #%d 个可操作控件（进程 %s，类名 %s，位置 %d,%d %d×%d）"
          % (len(items), info["pid"], info["class"],
             info["rect"][0], info["rect"][1], info["rect"][2], info["rect"][3]))
    if saved:
        print("  快照：%s" % saved)
    if shot:
        print("  截图：%s" % shot)
    print()

    if not items:
        print("这个窗口读不出可操作的控件。常见原因：")
        print("  · Qt / 自绘界面（微信就属于这类）—— UIA 树是空的")
        print("  · Chromium 内核（浏览器、Electron 应用）—— 只暴露窗口外壳")
        print("  · 界面全被遮住或窗口被最小化了")
        print("  下一步：改用视觉方式 —— python look.py --window \"%s\" --shot --grid 200"
              % info["title"][:16])
        return

    rows = []
    for it in items:
        pat = ",".join(it["patterns"][:3]) or "-"
        rows.append(["#%d" % it["ref"], it["type"], it["name"][:30] or "-",
                     state_text(it["state"]),
                     "%d,%d" % (it["center"][0], it["center"][1]), pat])
    print(_win.table(rows, ["编号", "类型", "名称", "状态", "中心坐标", "能做什么"]))

    if changes is not None:
        print()
        print(render_diff(changes, old_ts,
                          time.strftime("%Y-%m-%dT%H:%M:%S")))

    print()
    print("点哪个：python act.py click --ref 3 --window \"%s\"" % info["title"][:16])
    print("  （--ref 里的编号以**这份快照**为准；act.py 会按 uid 复查一遍，")
    print("    控件没了就拒绝执行，不会点到别的地方去。）")
    print("  （窗口里的细线框和编号是刚才那张截图上的，看清了就按上面的命令点。）")


if __name__ == "__main__":
    main()
