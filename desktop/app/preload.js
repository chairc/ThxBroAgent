/**
 * 预加载脚本: contextBridge最小暴露面(隔离红线)
 * renderer仅经此API与主进程通信, 无Node能力。
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('appPanel', {
  getConfig: () => ipcRenderer.invoke('get-config'),
  pickDirectory: () => ipcRenderer.invoke('pick-directory'),
  saveConfig: (cfg) => ipcRenderer.send('save-config', cfg),
  approveCommand: (cmdId, decision) => ipcRenderer.send('approve-command', { cmdId, decision }),
  setMode: (mode) => ipcRenderer.send('set-mode', mode),
  // Always-Allow规则管理(S1.2/S3): 列表查询与删除(结果经sidecar-event的rules事件回传)
  listRules: () => ipcRenderer.send('list-rules'),
  removeRule: (program) => ipcRenderer.send('remove-rule', program),
  // AE: 会话目录授权请求确认(云端request_dirs帧→pending_dirs事件→此处放行)
  allowDirs: (dir) => ipcRenderer.send('allow-dirs', dir),
  login: () => ipcRenderer.invoke('login'),
  logout: () => ipcRenderer.invoke('logout'),
  // sidecar事件流订阅(status/pending_command/command_result)
  onSidecarEvent: (handler) => ipcRenderer.on('sidecar-event', (_e, event) => handler(event)),
  // 登录态订阅(令牌刷新/过期)
  onAuthState: (handler) => ipcRenderer.on('auth-state', (_e, state) => handler(state)),
});
