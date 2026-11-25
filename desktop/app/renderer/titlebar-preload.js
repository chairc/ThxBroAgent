// 标题条preload(0.3.26, 最小能力面): 仅开放菜单弹层动作,
// 与web-preload.js同思路——contextBridge白名单暴露, renderer无Node能力
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('titlebar', {
  /** 打开顶栏菜单弹层: id=菜单标识(file/edit/view/window/help), x=按钮左缘DIP */
  openMenu: (id, x) => ipcRenderer.send('titlebar-menu', { id, x }),
});
