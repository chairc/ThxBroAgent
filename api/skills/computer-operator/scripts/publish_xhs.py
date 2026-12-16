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

"""小红书创作服务平台 · 一键发布（视频 / 图文）

把「查重 → 上传 → 填文案 → 勾 AI 声明 → 发布 → 核验」整条链固化成一条命令。

用法：
  python publish_xhs.py --video "成片12_xxx.mp4" --title "标题" --body "简介"
  python publish_xhs.py --video "..." --title "..." --body "..." --schedule "2026-10-18 12:30"
  python publish_xhs.py --image "封面.png" --title "..." --body "..."   # 图文

说明：
  - 复用网页层的独立浏览器实例（默认端口 9223，profile 登录一次长期有效）。
    实例没起会先起一个，但**登录态必须已存在**（脚本不代登录）。
  - 默认勾「笔记含AI合成内容」声明（平台对 AI 内容的合规要求）。
  - 发布按钮是 closed Shadow DOM 自定义元素 <xhs-publish-btn>，坐标取几何中心
    (674, 680)，这是实测稳定的位置。
  - 发布前自动查重：进笔记管理比对标题，已发过则退出（退出码 7）。
"""
import sys
import time
import json
import argparse
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _cdp


PORT = 9223
PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish?target={target}"
NOTE_MANAGER = "https://creator.xiaohongshu.com/new/note-manager"
HOME = "https://creator.xiaohongshu.com/new/home"


def js_bool(expr):
    """执行 JS，返回 bool"""
    return bool(tab.eval_js("Boolean(%s)" % expr))


def find_leaf(text, tab, contains=False, scroll=True):
    """找可见元素，返回 {x,y} 或 None

    contains=True 用 includes 匹配（下拉选项文字可能带空格/换行）。
    取「面积最小」的匹配节点。
    scroll=False 时不 scrollIntoView（下拉 popover 滚了反而会跑出视口）。"""
    match = "t.includes(tgt)" if contains else "t===tgt"
    scrolljs = "els[0].scrollIntoView({block:'center'});" if scroll else ""
    js = """(()=>{
      const tgt=%s;
      const els=[...document.querySelectorAll('*')].filter(e=>{
        const t=(e.innerText||'').trim();
        const r=e.getBoundingClientRect();
        return %s && r.width>0&&r.height>0;});
      if(!els.length) return 'null';
      els.sort((a,b)=>{const ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
        return ra.width*ra.height-rb.width*rb.height;});
      %s
      const r=els[0].getBoundingClientRect();
      return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2),
        txt:(els[0].innerText||'').trim().slice(0,20)});
    })()""" % (json.dumps(text), match, scrolljs)
    raw = tab.eval_js(js)
    try:
        return json.loads(raw)
    except Exception:
        return None


def ensure_instance():
    """确保独立实例在跑（端口 9223）"""
    if _cdp._alive(PORT):
        return
    _cdp.launch(browser="edge", port=PORT, exe=None, profile=None, wait=True)
    time.sleep(1)


def check_duplicate(title):
    """进笔记管理，比对标题是否已发过。返回 True 表示发过"""
    tab.navigate(NOTE_MANAGER, wait_seconds=10)
    time.sleep(3)
    text = tab.eval_js("document.body.innerText")
    # 标题可能被列表截断，用标题前 8 字比对（去空格）
    key = title.replace(" ", "").replace("　", "")[:8]
    return key in text.replace(" ", "").replace("　", "")


def fill_title_body(title, body):
    # 标题
    tab.eval_js("""(()=>{const i=[...document.querySelectorAll('input')]
      .find(e=>(e.placeholder||'').includes('填写标题'));
      if(!i) return false; i.scrollIntoView({block:'center'}); i.focus(); return true;})()""")
    time.sleep(0.4)
    tab.insert_text(title)
    time.sleep(0.5)
    got = tab.eval_js("""(()=>{const i=[...document.querySelectorAll('input')]
      .find(e=>e===document.activeElement); return i?i.value:''})()""")
    assert got == title, "标题读回不一致：%r != %r" % (got, title)

    # 正文（contenteditable）
    tab.eval_js("""(()=>{const el=[...document.querySelectorAll('[contenteditable=true]')][0];
      if(!el) return false; el.scrollIntoView({block:'center'}); el.focus(); return true;})()""")
    time.sleep(0.4)
    tab.insert_text(body)
    time.sleep(0.6)


def _find_arrow():
    # 关键1：从文字节点向上找**它自己的 d-select 祖先**，suffix 必须取这个
    # 祖先内部的——盲目向上 5 层 querySelector 会拿到兄弟 select（如「添加地点」）的箭头。
    # 关键2：先滚进视口。表单高（视频上传后）时声明栏会掉到视口外，
    # elementFromPoint=null、点击落空。
    return json.loads(tab.eval_js("""(()=>{
      const els=[...document.querySelectorAll('*')].filter(e=>(e.innerText||'').trim()==='添加内容类型声明');
      const el=els[els.length-1];
      if(!el) return 'null';
      let cur=el, sel=null;
      while(cur){
        if((cur.className||'').toString().split(' ').includes('d-select')){sel=cur;break;}
        cur=cur.parentElement;
      }
      if(!sel) return 'null';
      sel.scrollIntoView({block:'center'});
      const suf=sel.querySelector('.d-select-suffix');
      if(!suf) return 'null';
      const r=suf.getBoundingClientRect();
      return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});
    })()"""))


def _dropdown_open():
    """下拉 popover 是否展开（「虚构演绎，仅供娱乐」是选项列表特有项，
    页面其他地方不出现）。"""
    return tab.eval_js("""(()=>{
      const els=[...document.querySelectorAll('*')].filter(e=>{
        const t=(e.innerText||'').trim(); const r=e.getBoundingClientRect();
        return t==='虚构演绎，仅供娱乐'&&r.width>0&&r.height>0;
      });
      return els.length>0;
    })()""")


def _decl_selected():
    """验证声明 select 的标签文字是否已是「笔记含AI合成内容」
    注意：勾选后下拉收起，全页该文字只出现 1 次（就是标签本身）——
    旧的 count>=2 判断是错的。"""
    return tab.eval_js("""(()=>{
      const w=[...document.querySelectorAll('.d-select-wrapper')].find(x=>
        (x.innerText||'').includes('笔记含AI合成内容'));
      return Boolean(w);
    })()""")


def check_ai_decl():
    """勾「笔记含AI合成内容」

    实测坑：点「添加内容类型声明」的文字区不展开下拉——**触发器是右侧的
    下拉箭头**（.d-select-suffix）。点箭头展开，再点选项（选项是 popover，
    找的时候不许 scroll），最后点空白收起。
    下拉展开偶发失败（点了没反应/选项渲染慢），所以整体最多重试 3 轮，
    每轮：点箭头 → 轮询选项最多 8s → 点选项 → 验证出现 ≥2 次。"""
    time.sleep(1.0)
    for attempt in range(3):
        # 已勾上的话 select 文字会变，直接返回成功
        if _decl_selected():
            return True
        # 等箭头出现（上传后声明栏才渲染）
        p = None
        for _ in range(6):
            p = _find_arrow()
            if p:
                break
            time.sleep(1.0)
        if not p:
            print("  [warn] 找不到声明下拉的箭头（第%d轮）" % (attempt + 1))
            continue
        # 下拉已经开着就别再点箭头——点了会把它收起（开关二象性）
        if not _dropdown_open():
            force_click(p["x"], p["y"])
        # 轮询下拉选项
        o = None
        for _ in range(8):
            time.sleep(1.0)
            o = find_leaf("笔记含AI合成内容", tab, contains=True, scroll=False)
            if o:
                break
        if not o:
            print("  [warn] 下拉选项未出现（第%d轮），重试" % (attempt + 1))
            tab.press_key("Escape")
            time.sleep(1.0)
            continue
        force_click(o["x"], o["y"])
        time.sleep(1.2)
        # 验证：select 标签文字已变为已选项
        if _decl_selected():
            force_click(820, 120)   # 收起下拉
            time.sleep(1.0)
            return True
        print("  [warn] 选项点了但验证未过（第%d轮），重试" % (attempt + 1))
    print("  [warn] AI 声明 3 轮均失败，放弃")
    return False


def publish_now():
    """点发布按钮（closed Shadow DOM 自定义元素 <xhs-publish-btn>）

    不写死坐标 —— 用 host 的实时几何中心。红钮占栏内右段，中心取 x 的 64%。
    （栏 680×90，红钮靠右，实测中心在 x≈674 当栏 x 从 270 起时。）"""
    raw = tab.eval_js("""(()=>{
      const els=[...document.querySelectorAll('xhs-publish-btn')].map(e=>{
        const r=e.getBoundingClientRect();
        return {x:r.x,y:r.y,w:r.width,h:r.height};
      }).filter(p=>p.w>0&&p.h>0);
      if(!els.length) return 'null';
      // 取最靠下、最大的那个（主发布栏）
      els.sort((a,b)=>(b.y-a.y)||(b.w-a.w));
      const e=els[0];
      return JSON.stringify({x:Math.round(e.x+e.w*0.64),y:Math.round(e.y+e.h/2)});
    })()""")
    try:
        p = json.loads(raw)
    except Exception:
        print("  [warn] 找不到发布栏 <xhs-publish-btn>")
        return False
    force_click(p["x"], p["y"])
    time.sleep(6)
    return "/publish/success" in tab.meta()


def delete_note(title):
    """按标题删除笔记。流程：hover 卡片 → 点该行删除按钮 → 确认弹窗点「确定」
    返回 True=已删（刷新后列表无此标题）。"""
    tab.navigate(NOTE_MANAGER, wait_seconds=10)
    time.sleep(4)
    js_pos = """(()=>{
      const els=[...document.querySelectorAll('*')].filter(e=>(e.innerText||'').trim()===%s);
      const e=els[els.length-1];
      if(!e) return 'null';
      return JSON.stringify({y:Math.round(e.getBoundingClientRect().y)});
    })()""" % json.dumps(title)
    p = json.loads(tab.eval_js(js_pos))
    if not p:
        print("  列表中没找到该笔记，无需删除")
        return True
    tab.call("Input.dispatchMouseEvent", type="mouseMoved", x=500, y=p["y"], button="none")
    time.sleep(1.2)
    js_del = """(()=>{
      const dels=[...document.querySelectorAll('.note-card__action-btn--del')].map(e=>{
        const r=e.getBoundingClientRect();
        return {x:Math.round(r.x+r.width/2), y:Math.round(r.y+r.height/2)};
      }).filter(o=>Math.abs(o.y-%d)<120);
      return JSON.stringify(dels);
    })()""" % p["y"]
    dels = json.loads(tab.eval_js(js_del))
    if not dels:
        print("  [warn] 找不到删除按钮")
        return False
    force_click(dels[0]["x"], dels[0]["y"])
    time.sleep(2)
    # 确认弹窗。实测坑：弹窗可能只渲染出隐形 mask（内容不显形），
    # 全屏 .d-modal-mask 挡住一切且找不到「确定」——点一下 mask 就显形。
    c = None
    for _ in range(5):
        c = json.loads(tab.eval_js("""(()=>{
          const btn=[...document.querySelectorAll('button')].find(b=>(b.innerText||'').trim()==='确定');
          if(!btn) return 'null';
          const r=btn.getBoundingClientRect();
          return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});
        })()"""))
        if c:
            break
        has_mask = tab.eval_js("Boolean(document.querySelector('.d-modal-mask'))")
        if has_mask:
            tab.click_at(640, 300)   # 点 mask 显形
            time.sleep(1.5)
        else:
            time.sleep(1.0)
    if not c:
        print("  [warn] 确认弹窗没出现")
        return False
    tab.click_at(c["x"], c["y"])
    time.sleep(3)
    # 刷新核验
    tab.navigate(NOTE_MANAGER, wait_seconds=10)
    time.sleep(4)
    gone = title not in tab.eval_js("document.body.innerText")
    print("  删除", "成功" if gone else "失败（列表仍可见）")
    return gone


def verify_published(title, schedule=None):
    """发布后回读校验：进笔记管理，定位该笔记的卡片，读回它的真实状态

    以前只查"标题出现在页面文字里"——列表有标题不等于状态对：
    定时时间没设上、状态卡在别处，都算"看起来成功但没生效"（静默失配，
    血泪教训）。所以这里把卡片文字整块读回来核对：
      - 状态词（定时发布 / 审核中 / 已发布 / 未通过）
      - 定时发布时，设定的时间串必须出现在卡片文字里
    返回 (ok, 状态摘要)。
    """
    tab.navigate(NOTE_MANAGER, wait_seconds=10)
    time.sleep(4)
    key = title.replace(" ", "").replace("　", "")[:8]
    js = """(()=>{
      const norm=s=>(s||'').replace(/[\\s\\u3000]/g,'');
      const key=%s, titleLen=%d;
      const els=[...document.querySelectorAll('*')].filter(
        e=>e.children.length<3 && norm(e.innerText).includes(key));
      const e=els[els.length-1];
      if(!e) return 'null';
      // 往上爬到「卡片」级容器：卡片文字明显比标题长就停
      let card=e, hops=0;
      while(card.parentElement && hops<8){
        card=card.parentElement; hops++;
        if(norm(card.innerText).length > titleLen+20) break;
      }
      return JSON.stringify({text:(card.innerText||'').slice(0,400)});
    })()""" % (json.dumps(key), len(key))
    raw = tab.eval_js(js)
    if raw == "null" or not raw:
        return False, "列表里没找到该笔记"
    try:
        card_text = json.loads(raw)["text"]
    except Exception:
        return False, "读卡片失败"
    norm_card = card_text.replace(" ", "").replace("　", "")
    status = None
    for w in ("定时发布", "审核中", "已发布", "未通过", "存草稿"):
        if w in norm_card:
            status = w
            break
    detail = status or "状态未知（卡片文字前 60 字：%s）" % card_text[:60]
    if schedule:
        sched_key = schedule.replace(" ", "").replace("　", "")
        # 页面显示可能是 2026-10-17 10:00 或 10-17 10:00，两种都认
        short = sched_key[5:] if len(sched_key) >= 16 else sched_key
        if sched_key not in norm_card and short not in norm_card:
            return False, "定时时间没回读出来（卡片状态：%s）" % detail
        detail += "，定时时间已核验：%s" % schedule
    return True, detail



    """带遮挡清理的点击。实测坑：d-select 下拉「收起」后常留下透明幽灵层
    （截图看不见、elementFromPoint 却命中 .d-dropdown-wrapper），吞掉后续
    所有坐标点击——这是 AI 声明/定时开关间歇失败的根因。
    点前检查目标点，若被幽灵层挡住先 display:none 藏掉再点。"""
    for _ in range(max_tries):
        top = tab.eval_js("""(()=>{
          const el=document.elementFromPoint(%d,%d);
          if(!el) return 'null';
          return el.closest('.d-dropdown-wrapper')?'ghost':'ok';
        })()""" % (x, y))
        if top != "ghost":
            break
        tab.eval_js("""(()=>{
          const el=document.elementFromPoint(%d,%d);
          const w=el&&el.closest('.d-dropdown-wrapper');
          if(w) w.style.display='none';
        })()""" % (x, y))
        time.sleep(0.3)
    tab.click_at(x, y)


def _sched_switch_state():
    """定时开关状态。坑：'unchecked'.includes('checked') 也是 True，
    必须 split 后精确比对 class。"""
    raw = tab.eval_js("""(()=>{
      const sw=document.querySelector('.post-time-switch-container .d-switch-simulator');
      if(!sw) return 'null';
      const cls=(sw.className||'').split(' ');
      return (cls.includes('checked')&&!cls.includes('unchecked'))?'on':'off';
    })()""")
    return raw


def set_schedule(when):
    """开定时开关并填时间。全程实时 DOM 定位：
    开关 = .post-time-switch-container .d-switch（先滚进视口）
    时间框 = value 形如 'YYYY-MM-DD HH:MM' 的 input（不硬编码年份）
    填完读回验证，不一致返回 False。"""
    tab.eval_js("""(()=>{const c=document.querySelector('.post-time-switch-container');
      if(c) c.scrollIntoView({block:'center'});})()""")
    time.sleep(1.0)
    if _sched_switch_state() == "off":
        # 实测：坐标点 d-switch 时灵时不灵（点在滑块指示器上不触发），
        # JS click 稳定有效（此开关不是 closed shadow DOM，JS click 可用）
        tab.eval_js("""(()=>{const c=document.querySelector('.post-time-switch-container .d-switch');
          if(c) c.click();})()""")
        time.sleep(1.5)
    if _sched_switch_state() != "on":
        print("  [warn] 定时开关未能打开")
        return False
    # 找时间输入框（按值的格式找，不硬编码年份）
    tab.eval_js("""(()=>{const inp=[...document.querySelectorAll('input')]
      .find(e=>/^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}$/.test(e.value||''));
      if(inp){inp.scrollIntoView({block:'center'}); inp.focus();} })()""")
    time.sleep(0.5)
    # 实测坑：①这个 picker 只认真实键盘事件（Input.insertText 合成事件不改状态），
    # 但它的 keydown 处理器又**吞空格**——所以日期用按键敲、空格用 insert_text 插、
    # 时间再用按键敲，最后 Enter 提交。②面板日历/时间列的点击不改状态，别走面板。
    # ③提交后组件会把输入框重置为内部状态，读回验证必须放在 blur 之后。
    tab.press_combo("ctrl+a")
    time.sleep(0.3)
    date_part, time_part = when.split(" ", 1)
    for ch in date_part:
        tab.press_key(ch)
        time.sleep(0.06)
    tab.insert_text(" ")
    time.sleep(0.2)
    for ch in time_part:
        tab.press_key(ch)
        time.sleep(0.06)
    tab.press_key("enter")
    time.sleep(0.8)
    tab.eval_js("document.activeElement && document.activeElement.blur()")
    time.sleep(1.0)
    # 读回验证（提交后组件会重置输入框，必须此时读）
    got = tab.eval_js("""(()=>{
      const inp=[...document.querySelectorAll('input')]
      .find(e=>/^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}$/.test(e.value||''));
      return inp?inp.value:'';
    })()""")
    if got != when:
        print("  [warn] 时间读回不一致：%r != %r" % (got, when))
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--video", help="视频文件路径")
    g.add_argument("--image", help="图片文件路径（图文发布）")
    ap.add_argument("--title", help="标题（≤20字）")
    ap.add_argument("--body", help="简介正文")
    ap.add_argument("--port", type=int, default=9223)
    ap.add_argument("--schedule", help="定时发布时间 'YYYY-MM-DD HH:MM'，缺省立即发布")
    ap.add_argument("--no-ai", action="store_true", help="不勾 AI 声明")
    ap.add_argument("--skip-dup", action="store_true", help="跳过查重")
    ap.add_argument("--delete", metavar="TITLE", help="只删除指定标题的笔记（不发布）")
    args = ap.parse_args()

    global tab
    ensure_instance()
    tabs = _cdp.targets(args.port)
    if not tabs:
        print("没有可用的标签页，实例可能没起来")
        sys.exit(1)
    tab = _cdp.CDP(args.port, tabs[0]["ws"])
    # 实测关键：浏览器窗口失焦时，d-select 的 popover 会被全局 blur 秒关，
    # AI 声明/定时面板全部点不开（间歇失败的终极根因）。每次开跑先置前。
    try:
        tab.call("Page.bringToFront")
        time.sleep(0.5)
    except Exception:
        pass

    if args.delete:
        sys.exit(0 if delete_note(args.delete) else 1)

    if not (args.video or args.image):
        print("❌ 需要 --video 或 --image（或用 --delete 删除笔记）")
        sys.exit(1)

    if not args.title or not args.body:
        print("❌ 发布需要 --title 和 --body")
        sys.exit(1)

    # 1) 查重
    if not args.skip_dup:
        if check_duplicate(args.title):
            print("❌ 这条标题已发过，退出（退出码 7）")
            sys.exit(7)
        print("[1] 查重通过，未发过")

    # 2) 进发布页
    target = "video" if args.video else "image"
    tab.navigate(PUBLISH_URL.format(target=target), wait_seconds=10)
    time.sleep(3)

    # 3) 上传
    path = args.video or args.image
    if not os.path.exists(path):
        print("❌ 文件不存在：", path)
        sys.exit(1)
    tab.set_file_input("input[type=file]", os.path.abspath(path))
    print("[2] 已上传：", os.path.basename(path))
    for _ in range(40):
        time.sleep(2)
        if js_bool("document.body.innerText.includes('填写标题')||document.body.innerText.includes('智能标题')"):
            print("[2] 编辑表单就绪")
            break

    # 4) 填文案
    fill_title_body(args.title, args.body)
    print("[3] 标题/正文已填并读回一致")
    # 失焦（否则正文框焦点会吞掉后续点击）
    tab.eval_js("document.activeElement && document.activeElement.blur()")
    time.sleep(0.5)

    # 5) AI 声明（不额外滚动——声明栏在上传后自然位置可直接点）
    if not args.no_ai:
        ok = check_ai_decl()
        print("[4] AI 声明", "已勾" if ok else "跳过")
        if not ok:
            print("❌ AI 声明未勾上，按规范中止发布（退出码 8）。请重跑本命令。")
            sys.exit(8)

    # 6) 定时 or 立即
    if args.schedule:
        ok = set_schedule(args.schedule)
        if not ok:
            print("❌ 定时设置失败，中止发布（退出码 9）")
            sys.exit(9)
        print("[5] 已设定时：", args.schedule)

    # 7) 发布
    if publish_now():
        print("✅ 发布成功（/publish/success）")
    else:
        print("⚠️ 未确认跳转 success，当前 URL：", tab.meta()[:80])
        sys.exit(2)

    # 8) 发布后回读校验（不只查标题出现 —— 状态和定时时间都要回读核对）
    time.sleep(1)
    ok, detail = verify_published(args.title, args.schedule)
    if not ok:
        print("❌ 回读校验未通过：%s" % detail)
        print("   笔记可能没发出去/定时没设上 —— 请到笔记管理人工确认。")
        sys.exit(3)
    print("✅ 回读校验通过：%s" % detail)


if __name__ == "__main__":
    main()
