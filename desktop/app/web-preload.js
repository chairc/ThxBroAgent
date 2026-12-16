// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

/**
 * Web主窗专用preload(AE/AG/AL/AQ): 远端Web页面的最小能力面
 *
 * pickFolder(系统文件夹选择对话框) + onNodeOnline(连接器上线事件订阅,
 * 免15s轮询等待) + allowDir(对话框即授权, 免面板二次确认)
 * + openLocalFile(会话本地文件卡片一键打开, AQ)——无Node能力、
 * 无配置读写(隔离红线); 与面板preload(appPanel)分置。
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('appWeb', {
  pickFolder: () => ipcRenderer.invoke('web-pick-folder'),
  allowDir: (dir) => ipcRenderer.invoke('web-allow-dir', dir),
  openLocalFile: (p) => ipcRenderer.invoke('web-open-local-file', p),
  onNodeOnline: (handler) => {
    const listener = () => handler();
    ipcRenderer.on('node-online', listener);
    return () => ipcRenderer.removeListener('node-online', listener);
  },
});
