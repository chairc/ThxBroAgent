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

"""OCR 兜底：给那些"控件树里读不到文字"的界面用

什么时候需要它：自绘界面（部分 Qt / 游戏 / 老软件）、浏览器里画在 canvas 上的东西、
或任何 UIA 只给你一张"图"不给文字的地方。桌面元素树能读到的，永远优先元素树 ——
OCR 是兜底，不是主力。

依赖（可选）：pip install rapidocr-onnxruntime
没有装也不报错 —— available() 返回 None，doctor 把它标成"可选未装"。

一个诚实的技术记录：Windows 自带的 Windows.Media.Ocr（零依赖）试过，在无头
PowerShell 上下文里 WinRT 异步对象拿不到结果（Status 恒为 null，语言列表为空），
**验证不过就不往里塞**。哪天验证通过了可以把它加成第一优先引擎。

用法：
  python ocr.py --image 截图.png
  python ocr.py --region 100,200,800,400     # 屏幕区域
  python ocr.py --window "某软件"             # 整个窗口
  python ocr.py --check                      # 只看引擎可用性
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _win      # noqa: E402

_ENGINE = None       # 缓存已加载的引擎实例（加载要一两秒，别每次调用都来一遍）
_ENGINE_NAME = None


def available():
    """探测可用引擎。返回引擎名，没有就返回 None。**绝不抛异常**"""
    global _ENGINE, _ENGINE_NAME
    if _ENGINE_NAME is not None:
        return _ENGINE_NAME
    try:
        from rapidocr_onnxruntime import RapidOCR   # noqa: F401
        _ENGINE_NAME = "rapidocr"
        return _ENGINE_NAME
    except Exception:
        _ENGINE_NAME = ""
        return None


def _engine():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _ENGINE = RapidOCR()
    return _ENGINE


def read_image_full(img):
    """对 PIL Image 做 OCR，**保留每个文字块的坐标框**
    返回 [{'text','score','cx','cy','box'}]，box 是 [[x,y]×4]（图像像素），
    按阅读顺序排好。引擎不可用返回 None。

    read_image() 是它的简化版（丢坐标只留文字）；
    vision.py 的编号/点击需要坐标，走这个。
    """
    if available() is None:
        return None
    import numpy as np
    arr = np.array(img.convert("RGB"))
    result, _elapse = _engine()(arr)
    if not result:
        return []
    out = []
    for item in result:
        # RapidOCR 的返回格式是 [box, text, score]，而且不同版本里 score
        # 一会儿是 float 一会儿是 str —— 全部强转，别信它。
        box, text, score = item[0], item[1], float(item[2])
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        out.append({"text": text, "score": score,
                    "cx": sum(xs) / len(xs), "cy": sum(ys) / len(ys),
                    "box": box})
    out.sort(key=lambda r: (r["cy"], r["cx"]))
    return out


def read_image(img):
    """对 PIL Image 做 OCR。返回 [(平均y, 文字, 置信度)]，按阅读顺序排好
    引擎不可用返回 None —— 调用方应提示安装，而不是当作"图里没字"。"""
    rows = read_image_full(img)
    if rows is None:
        return None
    return [(r["cy"], r["text"], r["score"]) for r in rows]


def read_region(region):
    """region = (left, top, right, bottom)，屏幕绝对坐标"""
    img = _win.grab_region(region)
    return read_image(img)


def main():
    ap = argparse.ArgumentParser(add_help=True, description="桌面代操作 · OCR 兜底")
    ap.add_argument("--image", metavar="PATH", help="识别一张图片")
    ap.add_argument("--region", metavar="X,Y,W,H", help="识别屏幕上这一块")
    ap.add_argument("--window", metavar="TITLE", help="识别某个窗口的完整内容")
    ap.add_argument("--pid", type=int, help="按进程号锁定窗口，比标题稳")
    ap.add_argument("--check", action="store_true", help="只检查引擎可用性")
    ap.add_argument("--min-score", type=float, default=0.5,
                    help="置信度下限，低于它的行不输出（默认 0.5）")
    args = ap.parse_args()

    if args.check:
        eng = available()
        if eng:
            print("OCR 引擎可用：%s" % eng)
            return 0
        print("OCR 引擎未安装（这是可选能力，不影响其它功能）。")
        print("  需要：pip install rapidocr-onnxruntime")
        return 4

    _win.setup_dpi()
    lines = None
    try:
        if args.image:
            from PIL import Image
            lines = read_image(Image.open(args.image))
        elif args.region:
            x, y, w, h = (int(v) for v in args.region.split(","))
            lines = read_region((x, y, x + w, y + h))
        elif args.window or getattr(args, "pid", None):
            win = (_win.find_window_by_pid(args.pid) if getattr(args, "pid", None)
                   else _win.find_window(name=args.window))
            if win is None:
                print("没找到窗口（--window「%s」/ --pid %s）。"
                      % (args.window or "", getattr(args, "pid", None) or ""))
                return 4
            r = win.BoundingRectangle
            lines = read_region((r.left, r.top, r.right, r.bottom))
        else:
            ap.print_help()
            return 2
    except Exception as e:
        print("OCR 失败：%r" % (e,))
        return 1

    if lines is None:
        print("OCR 引擎未安装，识别不了。可选安装：pip install rapidocr-onnxruntime")
        return 4
    if not lines:
        print("（这一块没有识别到文字）")
        return 4
    for _y, text, score in lines:
        if score >= args.min_score:
            print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
