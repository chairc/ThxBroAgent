# infrastructure/external/browser

浏览器自动化适配：Playwright/CDP、无障碍树、对话框与视觉点击兜底。

## 目录结构

```text
browser/
├── __init__.py  # 包入口
├── accessibility_snapshot.py  # 无障碍树驱动的元素引用(ref)机制 - 基于浏览器原生 accessibility tree 为可交互元素
├── dialog_supervisor.py  # JS原生对话框监督器 - 通过 page.on("dialog") 拦截 alert/confirm/prompt/beforeunload，
├── playwright_browser.py  # Playwright 浏览器组合入口与共享状态
├── playwright_browser_lifecycle.py  # 页面与浏览器生命周期、导航和加载等待
├── playwright_browser_snapshot.py  # 内容、无障碍树与页面快照
├── playwright_browser_interaction.py  # 交互职责门面（聚合各交互 Mixin 并保留 _click_impl 主流程）
├── playwright_browser_locator_mixin.py  # 元素定位与 SPA 回退（索引/语义/文本/ref 与 tag 校验）
├── playwright_browser_click_mixin.py  # 点击容错策略、可交互准备、目标点击与导航结果
├── playwright_browser_input_mixin.py  # 文本输入三级策略、参数分支与下拉选择四级容错
├── playwright_browser_action_mixin.py  # 对外动作入口（点击/输入/鼠标/按键/选择/滚动/控制台）
├── playwright_browser_network.py  # XHR/fetch 请求监听与查询
├── playwright_browser_dialog.py  # 页面原生对话框读取与响应
├── playwright_browser_support.py  # 浏览器适配器共享常量与URL纯函数
├── playwright_browser_fun.py  # 工业级DOM浏览器JS注入函数 - Shadow DOM穿透、语义化元素定位、SPA适配、阻塞元素检测
└── visual_click.py  # 视觉路径点击兜底 - 当常规选择器/ref/text定位全部失败时，调用多模态LLM分析截图，
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `accessibility_snapshot.py` | 无障碍树驱动的元素引用(ref)机制 - 基于浏览器原生 accessibility tree 为可交互元素 |
| `dialog_supervisor.py` | JS原生对话框监督器 - 通过 page.on("dialog") 拦截 alert/confirm/prompt/beforeunload， |
| `playwright_browser.py` | 实现 Browser 端口、持有共享页面状态并组合内部职责模块 |
| `playwright_browser_lifecycle.py` | 浏览器连接、页面生命周期、导航、加载和SPA就绪等待 |
| `playwright_browser_snapshot.py` | 页面内容、无障碍树、交互元素缓存和快照渲染 |
| `playwright_browser_interaction.py` | 交互职责门面：组合定位/点击/输入/动作 Mixin，保留 `_click_impl` 主流程（browser-click-split 产物） |
| `playwright_browser_locator_mixin.py` | 元素定位（索引/语义属性/XPath/文本四级/ref 双策略）与缓存刷新重试 |
| `playwright_browser_click_mixin.py` | 五级点击容错+视觉兜底、遮挡/隐藏/禁用准备、按 ref/text/index 点击与导航结果构建 |
| `playwright_browser_input_mixin.py` | 三级输入策略（keyboard→fill→JS）、输入分支与下拉选择四级容错 |
| `playwright_browser_action_mixin.py` | 对外动作统一加锁与指标记录：click/input/move_mouse/press_key/select_option/scroll/console_exec |
| `playwright_browser_network.py` | XHR/fetch 请求监听与请求记录查询 |
| `playwright_browser_dialog.py` | 原生对话框状态读取与响应 |
| `playwright_browser_support.py` | URL识别和适配器级共享配置 |
| `playwright_browser_fun.py` | 工业级DOM浏览器JS注入函数 - Shadow DOM穿透、语义化元素定位、SPA适配、阻塞元素检测 |
| `visual_click.py` | 视觉路径点击兜底 - 当常规选择器/ref/text定位全部失败时，调用多模态LLM分析截图；提示词按目标描述语言中英选择 | |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
