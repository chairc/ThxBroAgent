# 操作剧本

每个剧本都是"照着敲就能跑"的命令序列。**编号（`--ref N`）以你手上那份 `map.py` 快照为准** ——
窗口内容变过编号就会重排，动手前重新看一眼。

---

## 零、所有任务都一样的四步

```
① 看      屏幕上有什么、要操作的那个软件长什么样
② 编号    map.py 给界面里的控件编号 → #1 #2 #3，并给一张带编号框的截图
③ 动手    按编号点 / 输入 / 按键，优先走语义接口
④ 核对    --verify：界面到底变了什么
```

**不许跳步。** 尤其是 ① 和 ②：跳过"看"直接动手，等于闭着眼在别人电脑上按；
跳过"编号"直接猜坐标，就会遇到"点偏了 / 点错了还不知道"。

```bash
python scripts/map.py                                     # ① 看全局：有哪些窗口
python scripts/map.py --window "目标软件" --shot           # ② 编号 + 截图
python scripts/act.py click --ref 7 --window "目标软件" --verify   # ③④ 动手并核对
```

---

## 一、必做的开场：先只读摸一遍

第一次操作某个软件，**先切只读模式，把界面看明白**：

```bash
python scripts/guard.py --mode readonly
python scripts/map.py --window "某某软件" --shot
```

看三件事：
- 编号清单里有没有你要点的东西（有 → 按编号点，最稳）
- 截图里那些洋红框和编号对不对得上（对不上 → 界面比你想象的热闹，再看仔细点）
- 有没有灰掉的按钮、有没有输入框（`能做什么` 那一列会写明每个控件支持哪些语义动作）

摸清了再切回来：

```bash
python scripts/guard.py --mode confirm
```

**读不出控件**？别硬试，先问 doctor：

```bash
python scripts/doctor.py --window "某某软件"
```

它会告诉你：是后台挂起了、是自绘界面、还是对面权限比你高 —— 三种情况三条不同的路。

**想看这台机器整体"哪些软件能操作、走哪层"，一条命令扫全屏：**

```bash
python scripts/doctor.py --scan
```

---

## 二、原生 Windows 软件（文件资源管理器 / 系统设置 / 记事本类）

这类软件控件树完整，**一律用编号，不用坐标**。

```bash
# 编号
python scripts/map.py --window "文件资源管理器" --depth 7 --limit 200 --shot

# 假设清单里看到：#5 Button 新建  #9 Edit 搜索  #12 Button 删除
# 点"新建文件夹"
python scripts/act.py click --ref 5 --window "文件资源管理器" --verify

# 输入文件夹名（把焦点交给那个输入框的编号，不碰鼠标）
python scripts/act.py type --into-ref 9 --text "2026-10-15 归档" --verify --window "文件资源管理器"

# 回车确认
python scripts/act.py key --press "enter" --window "文件资源管理器"
```

**为什么是编号而不是名字**：窗口挪了位置，编号照样准（脚本每次动手前按指纹复查位置）；
而**同名控件同时存在**的时候（新版记事本的标签页实测有 3 个同名），按名字找必然歧义。

---

## 三、Qt 自绘软件（微信、爱思助手这类）—— 走视觉层

控件树是空的（UIA 只给两三个节点），但屏幕上的字是画出来的，OCR 看得到。
**用 vision.py 把「编号 → 按编号点 → diff 核对」原样搬到视觉通道**：

```bash
# ① 编号 + 带编号框截图（OCR 识别文字块）
python scripts/vision.py map --window "爱思助手" --shot

# ② 演练：只说会点哪个，不真点
python scripts/vision.py click --ref 20 --window "爱思助手" --dry-run

# ③ 真点 + 点完 diff 核对（真实鼠标，光标自动归位）
python scripts/vision.py click --ref 20 --window "爱思助手" --verify
```

三条纪律（和桌面层同源，但边界更紧）：

1. **点之前必复查**：重新 OCR，文字必须完全一致、同名取就近、漂移超 160px 拒绝（退出码 5）。
   界面重排过就重新 `map`，绝不按旧编号硬点。
2. **诚实边界要记牢**：OCR 只看得到"画出来的字"，点的是文字中心 ——
   图标按钮、无字按钮点不准；勾选翻转这类不改文字的变化 diff 看不到，
   要再 `map --shot` 拍一张比图。
3. **能走桌面层就别来这儿**：UIA 读得到 → map.py/act.py；是网页 → web.py；
   都读不到 → 才用 vision.py。它是兜底路线，不是主力。

> 什么时候确认"读不到"？先 `doctor.py --window "某软件"` 或
> `doctor.py --scan`（一次把屏幕上所有窗口判一遍，Qt 自绘会直接标"走视觉层"）。

老路子（look.py 坐标网格 + `act.py click --at`）仍然可用，但只作最后兜底 ——
坐标是图像信息，看得见但没法引用、没法核对，能用 OCR 编号就别用坐标。

---

## 四、浏览器 / Chromium 应用 —— 换工具，别硬上

实测：Edge、Chrome、Electron 类应用通过系统接口**只能看到窗口外壳**，网页里的按钮读不出来。

**所以网页操作不要用这套工具**，改用浏览器自动化（能按页面结构精确定位，可靠性高一个量级）。

唯一的例外：**点浏览器自己的界面**（地址栏、标签页、书签栏、下载按钮）。
这些是浏览器外壳，读得到：

```bash
python scripts/map.py --window "Microsoft Edge" --depth 5 --shot
# 里面能看到 最小化/最大化/关闭/应用栏/地址栏 之类的
```

---

## 五、填长表单

要点：**先在只读模式把字段全编号，再一口气填**，避免填到一半发现看错了。

```bash
python scripts/guard.py --mode readonly
python scripts/map.py --window "某某系统" --depth 8 --limit 200 --shot
```

拿到编号后（假设字段依次是 #11 姓名 / #14 手机 / #17 备注）：

```bash
python scripts/guard.py --mode confirm

python scripts/act.py type --into-ref 11 --text "张三" --verify --window "某某系统"
python scripts/act.py type --into-ref 14 --text "13800000000" --verify --window "某某系统"
python scripts/act.py type --into-ref 17 --text "10 月 15 日提交" --verify --window "某某系统"

# 核对整体
python scripts/act.py read --window "某某系统"
```

每个字段都要 `--verify`。**输入类动作不回读，等于"我以为我填了"。**

**最后那个"提交"按钮，让用户自己按。** 提交类动作会被闸门拦下来，这是故意的。

---

## 六、批量处理

批量 = "固定编号 + 循环"。**第一遍必须用演练模式确认位置对**：

```bash
# 1. 编号，找到"重命名"和"文件名输入框"分别是几号
python scripts/map.py --window "文件资源管理器" --shot

# 2. 演练：只说会点哪，不真点
python scripts/act.py click --ref 5 --window "文件资源管理器" --dry-run

# 3. 确认无误，去掉 --dry-run 真做一次，核对结果
python scripts/act.py click --ref 5 --window "文件资源管理器" --verify

# 4. 一套动作做完，编号多半已经变了（列表变了）→ 重新编号再继续
python scripts/map.py --window "文件资源管理器"
```

**批量时特别注意**：每处理完一个，列表内容就变了，**编号会重排**。
不要拿第一遍的编号一路用到底 —— 每一轮都重新 `map.py` 一次（或者用 `--ref` 失败了就停下来
看，它会明确告诉你编号失效，不会乱点）。

批量前先问清楚两件事：**范围有多大**（几个文件）、**可不可逆**（有没有备份）。

---

## 七、软件启动 + 等界面就绪

不要用"睡 5 秒"这种写法。用等窗口出现：

```bash
python scripts/act.py wait --window "某某软件" --timeout 30
```

配合后台启动（由调用方负责启动程序）之后：

```bash
python scripts/map.py | grep 某某软件          # 确认真的起来了
python scripts/map.py --window "某某软件" --shot
```

---

## 八、需要拖拽的场景

```bash
python scripts/act.py drag --from 300,400 --to 900,600 --settle 1.0
```

拖拽分 12 步移动，每一步都停一下 —— 一步到位的拖拽很多软件识别不到。
松手放在 `finally` 里，中途出错也会抬起左键（否则你之后点哪儿都在框选）。

---

## 九、收尾清单

任务做完，**逐条过一遍**：

- [ ] 切回 `confirm` 模式（`guard.py --mode confirm`）
- [ ] 清掉临时加的白名单（`guard.py --no-allowlist`）
- [ ] 删掉过程中的临时文件
- [ ] `guard.py --audit 20` 看一眼这轮到底做了什么（要回放截图就 `guard.py --timeline 20`）
- [ ] 有需要用户自己按的按钮，明确告诉他"剩这一步你来"
