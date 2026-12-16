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

// 标题条preload(0.3.26, 最小能力面): 仅开放菜单弹层动作,
// 与web-preload.js同思路——contextBridge白名单暴露, renderer无Node能力
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('titlebar', {
  /** 打开顶栏菜单弹层: id=菜单标识(file/edit/view/window/help), x=按钮左缘DIP */
  openMenu: (id, x) => ipcRenderer.send('titlebar-menu', { id, x }),
});
