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
 * 菜单模板纯决策模块(0.3.31) - 与auth_flow.js同思路: 不依赖electron的
 * 纯数据/纯决策层, 可独立单测(node:test零依赖)。
 *
 * 三类入口共用一份模板来源:
 * - 原生应用菜单(macOS/Linux可见, Windows自绘标题条形态下仅作快捷键宿主);
 * - Windows自绘标题条弹层(titlebar-menu IPC → 主进程Menu.popup);
 * - 托盘右键菜单。
 *
 * 生产收敛(0.3.31需求):
 * - 视图菜单"开发者工具"仅开发态注入(includeDevTools=!app.isPackaged),
 *   生产交付隐藏, 防终端用户误触; 快捷键随菜单项一并消失;
 * - 托盘右键菜单移除"连接器面板"入口——面板主入口收敛至 文件→连接器面板,
 *   审批/目录授权事件仍自动唤起面板(showPanel), 能力不受损。
 */

/** 状态模式显示名(托盘状态行/悬停提示共用) */
const MODE_LABELS = { auto: '自动放行', confirm: '逐条审批', readonly: '只读' };

/** 未知模式兜底: 原样回显, 杜绝"状态模式: undefined" */
function modeLabel(mode) {
  return MODE_LABELS[mode] || String(mode || '');
}

/**
 * 顶部应用菜单模板: [{id,label,items}], 原生菜单与标题条弹层共用。
 * @param {Object} opts
 * @param {(action: string) => void} opts.onAction 菜单动作分发(宿主=main.js webAction)
 * @param {boolean} opts.includeDevTools 是否注入"开发者工具"项(开发态true/生产false)
 * @param {string} opts.appAssistantName 应用助手形态名称
 */
function buildAppMenuTemplate({ onAction, includeDevTools, appAssistantName = '' }) {
  if (typeof onAction !== 'function') {
    throw new TypeError('buildAppMenuTemplate: onAction必须为函数');
  }
  const act = (action) => ({ click: () => onAction(action) });

  // 视图项按序组装: 开发者工具仅在开发态插于强制重载与缩放组之间,
  // 分隔符恒定依附缩放组, 生产态无悬空分隔符
  const viewItems = [
    { label: '重新加载', accelerator: 'CmdOrCtrl+R', ...act('reload') },
    { label: '强制重新加载', accelerator: 'Shift+CmdOrCtrl+R', ...act('force-reload') },
  ];
  if (includeDevTools) {
    viewItems.push({ label: '开发者工具', accelerator: 'Shift+CmdOrCtrl+I', ...act('devtools') });
  }
  viewItems.push(
    { type: 'separator' },
    { label: '实际大小', accelerator: 'CmdOrCtrl+0', ...act('zoom-reset') },
    { label: '放大', accelerator: 'CmdOrCtrl+Plus', ...act('zoom-in') },
    { label: '缩小', accelerator: 'CmdOrCtrl+-', ...act('zoom-out') },
    { type: 'separator' },
    { label: '全屏', accelerator: 'F11', ...act('fullscreen') },
  );

  return [
    {
      id: 'file', label: '文件',
      items: [
        { label: '显示主窗口', ...act('show-web') },
        { label: '连接器面板', ...act('show-panel') },
        { type: 'separator' },
        { label: '退出', accelerator: 'CmdOrCtrl+Q', ...act('quit') },
      ],
    },
    {
      id: 'edit', label: '编辑',
      items: [
        { label: '撤销', accelerator: 'CmdOrCtrl+Z', ...act('undo') },
        { label: '重做', accelerator: 'Shift+CmdOrCtrl+Z', ...act('redo') },
        { type: 'separator' },
        { label: '剪切', accelerator: 'CmdOrCtrl+X', ...act('cut') },
        { label: '复制', accelerator: 'CmdOrCtrl+C', ...act('copy') },
        { label: '粘贴', accelerator: 'CmdOrCtrl+V', ...act('paste') },
        { label: '全选', accelerator: 'CmdOrCtrl+A', ...act('select-all') },
      ],
    },
    { id: 'view', label: '视图', items: viewItems },
    {
      id: 'window', label: '窗口',
      items: [
        { label: '最小化', accelerator: 'CmdOrCtrl+M', ...act('minimize') },
        { label: '关闭', accelerator: 'CmdOrCtrl+W', ...act('close') },
      ],
    },
    {
      id: 'help', label: '帮助',
      items: [{ label: `关于${appAssistantName}`, ...act('about') }],
    },
  ];
}

/**
 * 托盘右键菜单模板(0.3.31起不含"连接器面板"入口)。
 * @param {Object} opts
 * @param {string} opts.mode 当前状态模式(auto/confirm/readonly)
 * @param {() => void} opts.onShowMain 显示主窗口
 * @param {() => void} opts.onQuit 退出(停sidecar后app.exit)
 */
function buildTrayMenuTemplate({ mode, onShowMain, onQuit }) {
  if (typeof onShowMain !== 'function' || typeof onQuit !== 'function') {
    throw new TypeError('buildTrayMenuTemplate: onShowMain/onQuit必须为函数');
  }
  return [
    { label: `状态模式: ${modeLabel(mode)}`, enabled: false },
    { type: 'separator' },
    { label: '显示主窗口', click: onShowMain },
    { type: 'separator' },
    { label: '退出', click: onQuit },
  ];
}

/** 托盘悬停提示文案 */
function trayTooltip(mode, appAssistantName = '') {
  return `${appAssistantName} · ${modeLabel(mode)}`;
}

module.exports = { buildAppMenuTemplate, buildTrayMenuTemplate, trayTooltip, modeLabel };
