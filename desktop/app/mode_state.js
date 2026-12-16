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
 * 权限模式状态决策(纯函数, 0.3.39) - 与menus.js同思路: 不依赖electron的
 * 纯决策层, node:test零依赖可测。
 *
 * 单一事实源: config.json的mode字段。三端同步链路(托盘tooltip/菜单、连接器
 * 面板徽标、sidecar上报云端Redis)均以此为准, 杜绝"托盘一次性快照"双源漂移。
 */

/** 合法权限模式: auto=自动放行 / confirm=逐条审批 / readonly=只读 */
const VALID_MODES = ['auto', 'confirm', 'readonly'];

/** 模式合法性: 阻断renderer异常/脏配置透传(非法值落盘会让下次启动回退失真) */
function isValidMode(mode) {
  return VALID_MODES.includes(mode);
}

/** 模式规范化: 非法/缺失回退confirm(与loadConfig兜底语义一致) */
function normalizeMode(mode) {
  return isValidMode(mode) ? mode : 'confirm';
}

/** save-config热更新判定: partial携带合法mode且与盘上不同才需补发set_mode帧 */
function isModeChanged(partialMode, cfgMode) {
  return isValidMode(partialMode) && partialMode !== cfgMode;
}

module.exports = { VALID_MODES, isValidMode, normalizeMode, isModeChanged };
