# 远程桌面（components/vnc）

基于 noVNC 的沙箱远程桌面查看组件；noVNC 依赖浏览器 API，统一通过客户端动态导入（SSR 安全）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `embedded-vnc.tsx` | 内嵌 VNC 视图：按会话加载画面，动态导入 `VNCViewer` |
| `vnc-overlay.tsx` | 会话详情中的远程桌面浮层（带关闭回调） |
| `vnc-viewer.tsx` | noVNC 画面挂载点：连接状态回调与只读模式控制 |

## 依赖边界

- 依赖 `@novnc/novnc`、`@/lib/local`（VNC WebSocket 地址解析）与 `@/i18n`。
- 仅在已登录会话详情中使用；连接凭据与地址由后端返回，不在前端硬编码。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
