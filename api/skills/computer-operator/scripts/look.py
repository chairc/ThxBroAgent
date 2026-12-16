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

"""感知层：一次调用，把屏幕上现在有什么说清楚

设计原则：**一次给全，别让模型来回问**。
  · 默认（无参数）→ 前台是哪个程序 + 所有可见窗口的清单
  · --window  → 那个窗口里有哪些可点的东西（带坐标）
  · --shot    → 存一张截图，并把路径打出来（模型可以直接看图）
  · --grid    → 截图叠坐标网格。**用视觉定位时一定要加**，
                模型在裸图上猜坐标误差能到几百像素，有网格能压到一格以内
  · --find    → 直接按名字找控件，返回该点哪里

用法示例：
  python look.py
  python look.py --window "记事本" --depth 6
  python look.py --window "剪映专业版" --shot --grid 200
  python look.py --find "开始剪辑" --window "剪映专业版"
"""

import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win  # noqa: E402

SHOT_DIR = os.path.join(os.path.expanduser("~"), ".workbuddy",
                        "desktop-operator", "shots")


# ---------- 网格标注 ----------
# 裸截图交给模型，它只能"感觉"坐标；叠上网格和刻度，它就能"读"坐标。

def annotate_grid(img, step=200, origin=(0, 0)):
    """在截图上叠坐标网格

    origin 是这张图的左上角在**屏幕**上的坐标。
    刻度必须标**屏幕绝对坐标**，不能标图内相对坐标 ——
    否则模型从裁剪图上读到的数字还要再加偏移量，一加错就点到别处。
    """
    from PIL import ImageDraw, ImageFont
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=22)
    except Exception:
        font = None
    W, H = img.size
    ox, oy = origin

    # 竖线：落在屏幕绝对坐标为 step 整数倍的位置
    x_abs = (ox // step) * step
    while x_abs <= ox + W:
        x = x_abs - ox
        if x >= 0:
            d.line([(x, 0), (x, H)], fill=(255, 60, 60), width=1)
            label = str(x_abs)
            box_w = 14 + 13 * len(label)
            d.rectangle([x + 1, 0, x + box_w, 30], fill=(255, 255, 255))
            d.text((x + 4, 3), label, fill=(200, 0, 0), font=font)
        x_abs += step

    y_abs = (oy // step) * step
    while y_abs <= oy + H:
        y = y_abs - oy
        if y >= 0:
            d.line([(0, y), (W, y)], fill=(60, 120, 255), width=1)
            label = str(y_abs)
            box_w = 14 + 13 * len(label)
            d.rectangle([0, y + 1, box_w, y + 31], fill=(255, 255, 255))
            d.text((4, y + 4), label, fill=(0, 60, 200), font=font)
        y_abs += step

    d.rectangle([0, 0, W - 1, H - 1], outline=(0, 0, 0), width=2)
    return img


def save_shot(img, tag):
    os.makedirs(SHOT_DIR, exist_ok=True)
    safe = "".join(ch for ch in tag if ch.isalnum() or ch in "-_")[:22] or "screen"
    path = os.path.join(SHOT_DIR, "%s_%s.png" % (time.strftime("%H%M%S"), safe))
    img.save(path)
    return path


def save_shot_png(png_bytes, tag):
    """存一张已经编码好的 PNG（浏览器截图走这条路 —— 字节直接落盘，不用重新编码）"""
    import io
    os.makedirs(SHOT_DIR, exist_ok=True)
    safe = "".join(ch for ch in tag if ch.isalnum() or ch in "-_")[:22] or "screen"
    path = os.path.join(SHOT_DIR, "%s_%s.png" % (time.strftime("%H%M%S"), safe))
    with open(path, "wb") as f:
        f.write(png_bytes)
    try:                        # 落盘后回读校验：损坏的 PNG 不许当作"已截图"
        from PIL import Image
        Image.open(io.BytesIO(png_bytes)).verify()
    except Exception:
        os.remove(path)
        return None
    return path


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser(add_help=True,
                                 description="桌面代操作 · 看（感知层）")
    ap.add_argument("--window", metavar="TITLE",
                    help="要看哪个窗口（标题子串）。省略 = 只看窗口清单")
    ap.add_argument("--pid", type=int, help="按进程号锁定窗口，比标题稳")
    ap.add_argument("--depth", type=int, default=6, help="控件树深度，默认 6")
    ap.add_argument("--limit", type=int, default=120, help="最多列多少个控件")
    ap.add_argument("--find", metavar="NAME", help="按名字找控件，返回该点哪里")
    ap.add_argument("--find-type", metavar="TYPE",
                    help="配合 --find：Button / Edit / MenuItem …")
    ap.add_argument("--shot", action="store_true", help="截图并给出路径")
    ap.add_argument("--grid", type=int, nargs="?", const=200, default=0,
                    metavar="STEP", help="截图叠坐标网格，可给网格间距（默认 200）")
    ap.add_argument("--region", metavar="X,Y,W,H",
                    help="只截这一块（屏幕绝对坐标 + 宽高）")
    ap.add_argument("--all", action="store_true", help="窗口清单包含无标题窗口")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    _win.setup_dpi()
    a = _win.uia()

    out = {"dpi_scale": _win.dpi_scale(), "screen": list(_win.screen_size())}

    # --- 现在前台是谁 ---
    try:
        fg = a.GetForegroundControl()
        out["foreground"] = {
            "title": (fg.Name or "").strip(),
            "pid": getattr(fg, "ProcessId", 0),
        }
    except Exception:
        out["foreground"] = {"title": "", "pid": 0}

    # --- 窗口清单（不带 --window / --find 时才刷）---
    if not args.window and not args.pid and not args.find:
        wins = _win.list_windows(include_hidden=args.all)
        out["windows"] = wins
        if args.json:
            _win.emit(out, True)
        else:
            print("屏幕：%d×%d（DPI 缩放 %.2f×）"
                  % (out["screen"][0], out["screen"][1], out["dpi_scale"]))
            print("前台：%s" % (out["foreground"]["title"] or "<无标题>"))
            print()
            if not wins:
                print("没看到可操作的窗口。")
            else:
                rows = []
                for w in wins:
                    mark = "●" if w["title"] == out["foreground"]["title"] else " "
                    rows.append([mark, w["title"][:38], w["class"][:20],
                                 "%d,%d" % (w["rect"][0], w["rect"][1]),
                                 "%d×%d" % (w["rect"][2], w["rect"][3])])
                print(_win.table(rows, ["", "窗口", "类名", "左上角", "尺寸"]))
                print("\n提示：想深入看某个窗口 → look.py --window \"标题片段\"")
        return

    # --- 锁定窗口 ---
    win = None
    if args.pid:
        # 按进程号找窗口走 _win 的纯 Win32 路径。
        # 自己 GetRootControl().GetChildren() 遍历会被慢窗口拖住几十秒。
        win = _win.find_window_by_pid(args.pid)
    else:
        target = args.window or (args.find and _win.find_window()) or None
        if target:
            win = _win.find_window(name=target if isinstance(target, str) else None)
        if win is None and not args.window:
            try:
                win = a.GetForegroundControl()
            except Exception:
                win = None

    if win is None:
        _win.die("没找到窗口「%s」。先跑一次 look.py 看窗口清单。" % (args.window or args.find))

    try:
        r = win.BoundingRectangle
        out["window"] = {"title": (win.Name or "").strip(), "pid": win.ProcessId,
                         "class": win.ClassName,
                         "rect": [r.left, r.top, r.right - r.left, r.bottom - r.top]}
    except Exception:
        _win.die("拿到窗口了，但读不出它的位置。")

    # --- 直接找控件 ---
    if args.find:
        c = _win.find_control(win, name=args.find, ctype=args.find_type)
        if c is None:
            out["found"] = None
            if args.json:
                _win.emit(out, True)
            else:
                print("窗口「%s」里没有名字含「%s」的控件。"
                      % (out["window"]["title"], args.find))
                print("下一步：加 --shot --grid 200 截图，改用视觉找。")
            sys.exit(4)
        cr = c.BoundingRectangle
        cx, cy = cr.left + (cr.right - cr.left) // 2, cr.top + (cr.bottom - cr.top) // 2
        out["found"] = {
            "name": (c.Name or "").strip(), "type": c.ControlTypeName,
            "rect": [cr.left, cr.top, cr.right - cr.left, cr.bottom - cr.top],
            "center": [cx, cy],
        }
        if args.json:
            _win.emit(out, True)
        else:
            print("找到了：%s「%s」" % (c.ControlTypeName, out["found"]["name"]))
            print("  位置 %d,%d  尺寸 %d×%d"
                  % (cr.left, cr.top, cr.right - cr.left, cr.bottom - cr.top))
            print("  点这里 → act.py click --at %d,%d" % (cx, cy))
        return

    # --- 控件树 ---
    ctrls = _win.walk_controls(win, max_depth=args.depth, limit=args.limit)
    out["controls"] = ctrls

    if args.shot or args.grid:
        try:
            if args.region:
                x, y, w, h = (int(v) for v in args.region.split(","))
                box = (x, y, x + w, y + h)
            elif args.grid:
                # 要网格就得看整屏，不然屏幕坐标系没法标
                box = None
            else:
                x, y, w, h = out["window"]["rect"]
                box = (x, y, x + w, y + h)
            img = _win.grab_region(box)
            if args.grid:
                img = annotate_grid(img, args.grid, origin=(box[0], box[1]) if box else (0, 0))
            p = save_shot(img, out["window"]["title"] or "screen")
            out["shot"] = p
        except Exception as e:
            out["shot_error"] = repr(e)

    if args.json:
        _win.emit(out, True)
        return

    w = out["window"]
    print("窗口：%s" % w["title"])
    print("  进程号 %s | 类名 %s" % (w["pid"], w["class"]))
    print("  位置 %d,%d  尺寸 %d×%d（坐标已按 %s 表示）"
          % (w["rect"][0], w["rect"][1], w["rect"][2], w["rect"][3],
             "物理像素" if _win.DPI_MODE == "aware" else "逻辑像素"))
    if out.get("shot"):
        print("  截图：%s" % out["shot"])
    print()

    if not ctrls:
        print("这个窗口读不出控件。常见原因：")
        print("  · 是 Qt / 自绘界面（微信就属于这类）—— UIA 树是空的")
        print("  · 是 Chromium 内核（浏览器、Electron 应用）—— 只暴露窗口外壳")
        print("  下一步：look.py --window \"%s\" --shot --grid 200 走视觉定位。"
              % w["title"][:16])
        return

    rows = []
    for c in ctrls:
        rows.append([c["type"], c["name"][:34], "%d,%d" % (c["center"][0], c["center"][1]),
                     "%d×%d" % (c["rect"][2], c["rect"][3]), c["depth"]])
    print(_win.table(rows, ["类型", "名称", "中心坐标", "尺寸", "层"]))
    print("\n共 %d 个可操作控件。点哪个 → act.py click --at 中心坐标" % len(ctrls))


if __name__ == "__main__":
    main()
