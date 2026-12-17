# 界面偏好与交互辅助（lib/ui）

界面动效偏好、主题切换过渡、快捷键表、剪贴板、Web 通知与 effect 调度等浏览器侧辅助逻辑。

## 目录内容

| 文件 | 职责 |
|---|---|
| `motion.ts` | 动效偏好三态（跟随系统 / 开 / 关）的存储键、`<html data-motion>` 属性解析与生效规则 |
| `motion-transition.ts` | 视图切换入场过渡：`playContentEnter`（页面 / 选项卡，200ms、上移 6px + 微缩放，与前台 `motion-route` 页面切换同参数）与 `playPanelEnter`（侧栏前后台切换，200ms 横向位移），统一读取 `globals.css` 动效 token，不支持 Web Animations 时静默跳过 |
| `theme-transition.ts` | 主题切换的 View Transitions 交叉淡化；不支持或动效关闭时直接写入 |
| `theme-registry.ts` | 主题风格（与明暗模式正交的第二条轴）：id 列表、默认风格、`localStorage` 键、`<html data-theme>` 写入与未知值回落 |
| `shortcuts.ts` | 快捷键动作单一事实源：`HOTKEY_ROUTE_MAP`、`HOTKEY_MORE`、`SEND_MESSAGE_ACTION`、`SHORTCUT_ENTRIES`（含各自的默认组合键） |
| `shortcut-bindings.ts` | 快捷键自定义绑定：默认 Alt+字母、`localStorage` 持久化、冲突抢占、组合键解析与展示格式化 |
| `chat-flow-prefs.ts` | 对话流本机偏好：右侧操作面板自动展开 / 运行中发送方式（排队/立即发送）/ 工具明细展示（简洁/详细），逐字段回落默认、订阅广播与跨标签页同步 |
| `assistant-style.ts` | 助理风格取值：语气档位与人设预设清单、默认值、`normalizeAssistantStyle`（未知枚举逐字段回落）与 `isSameAssistantStyle` 脏态比较；数据本身由服务端按用户持久化 |
| `clipboard.ts` | 复制文本，非安全上下文回退 `execCommand` |
| `web-notify.ts` | 页面不可见时的完成/失败浏览器通知，降级为标题角标 |
| `defer.ts` | 将 effect 内的加载推迟到微任务，规避 `set-state-in-effect` |
| `motion.test.ts` / `motion-transition.test.ts` / `theme-transition.test.ts` / `theme-registry.test.ts` / `shortcuts.test.ts` / `shortcut-bindings.test.ts` / `chat-flow-prefs.test.ts` / `assistant-style.test.ts` | 上述纯逻辑单测 |

## 模块入口

- 动效：`resolveMotionEnabled` / `applyMotionAttribute` / `MOTION_ATTR`；切换过渡 `playContentEnter` / `playPanelEnter`。
- 主题：`runThemeTransition`；主题风格 `THEME_IDS` / `THEME_REGISTRY` / `DEFAULT_THEME_ID` / `THEME_STORAGE_KEY` / `THEME_ATTR` / `normalizeThemeId` / `applyThemeAttribute`。
- 快捷键：`HOTKEY_ROUTE_MAP` / `SHORTCUT_ENTRIES` / `DEFAULT_SHORTCUT_BINDINGS` / `setShortcutBinding` / `comboFromKeyboardEvent` / `formatCombo`。
- 对话流偏好：`CHAT_FLOW_PREFS_STORAGE_KEY` / `DEFAULT_CHAT_FLOW_PREFS` / `normalizeChatFlowPrefs` / `getChatFlowPrefs` / `setChatFlowPrefs` / `subscribeChatFlowPrefs`；React 侧经 `@/hooks/use-chat-flow-prefs` 订阅。
- 助理风格：`ASSISTANT_TONES` / `ASSISTANT_PERSONA_PRESETS` / `DEFAULT_ASSISTANT_STYLE` / `PERSONA_TEXT_MAX` / `normalizeAssistantStyle` / `isSameAssistantStyle`。

## 依赖边界

- 只依赖浏览器标准 API 与 `@/i18n`；不导入组件与 Provider（Provider 反向消费本目录）。
- 偏好仅存本机 `localStorage`，不参与鉴权、不上传。

## 验证方式

```bash
pnpm test src/lib/ui
pnpm exec tsc --noEmit
```
