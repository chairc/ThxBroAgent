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
 * 桌面端前端资源缓存护栏(纯函数, 可独立单测)
 *
 * 现象: exe 升级后仍显示上一版前端文案(Electron 复用旧页面资源)。
 * 策略: 仅当"应用版本号"与上次成功加载时记录的版本不同才清一次 HTTP 缓存;
 * 版本相同不清, 避免每次启动都清导致首屏变慢。
 */

/** @returns {boolean} 是否需要清理前端资源缓存 */
function needsCacheReset(currentVersion, cachedVersion) {
  if (!currentVersion) return false;
  return String(currentVersion) !== String(cachedVersion || '');
}

module.exports = { needsCacheReset };
