/**
 * 桌面客户端主窗preload(AE web-preload.js)注入的最小能力面类型声明
 * 仅桌面壳上下文存在; 浏览器/SSR下window.appWeb为undefined。
 */
export {}

declare global {
  interface Window {
    appWeb?: {
      /** 系统文件夹选择对话框(挂主窗模态), 取消返回null */
      pickFolder: () => Promise<string | null>
      /** 对话框即授权(AL): 选定目录直接加入授权并热更新, 免面板二次确认 */
      allowDir: (dir: string) => Promise<boolean>
      /** 订阅连接器上线事件(AG事件驱动, 免轮询等待); 返回退订函数 */
      onNodeOnline: (handler: () => void) => () => void
      /** 快速打开本机文件(AQ: 会话本地文件卡片入口), 系统默认程序打开 */
      openLocalFile: (path: string) => Promise<{ ok: boolean; error?: string }>
    }
  }
}
