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
 * 认证流纯决策模块(BK轮)
 *
 * 定位: 桌面端认证链路的可单测决策层——Electron主进程(main.js)持有
 * 网络与进程副作用, 本模块只做无副作用判定(JWT预检/刷新节流/凭证
 * 失效分类/登录接管门控), 使振荡防护逻辑可在node:test下独立回归。
 *
 * 背景实证(5f5d28b): tryRefresh/handleAuthRejected调用先行而定义缺失,
 * 且refreshCooldownUntil只写不读——localStorage携带"未过期access+已失效
 * refresh"时, 1.5s登录轮询形成"接管→刷新失败→清空→再接管"振荡,
 * 双卡每周期交替闪烁且sidecar反复stop/spawn。
 */
'use strict';

/**
 * JWT本地预检(只解payload不验签): 过期令牌拿去握手必被服务端403拒绝,
 * 且会让连接器陷入"死令牌定时重试"循环
 * @param {string} token - JWT访问令牌
 * @param {number} [skewSeconds=60] - 提前量(秒), 临期视为过期
 * @returns {boolean} 过期或无法解析时true(fail-safe)
 */
function tokenExpired(token, skewSeconds = 60) {
  try {
    const payloadPart = String(token).split('.')[1];
    if (!payloadPart) return true;
    const payload = JSON.parse(
      Buffer.from(payloadPart.replace(/-/g, '+').replace(/_/g, '/'), 'base64').toString('utf-8'),
    );
    return typeof payload.exp !== 'number' || payload.exp * 1000 <= Date.now() + skewSeconds * 1000;
  } catch {
    return true;
  }
}

/**
 * 刷新节流判定: 冷却窗口内不发起刷新(短路), 防刷新失败后登录轮询
 * 每1.5s反复撞刷新接口(403循环打爆服务端)
 * @param {number} nowMs - 当前时刻(毫秒)
 * @param {number} cooldownUntilMs - 冷却截止时刻(毫秒)
 * @returns {boolean} 允许发起刷新时true
 */
function shouldAttemptRefresh(nowMs, cooldownUntilMs) {
  return !(nowMs < cooldownUntilMs);
}

/**
 * 凭证失效分类: 4xx为服务端明确拒绝(refresh token已轮换/过期/被清理,
 * 重试无意义, 应清除本地死凭证), 其余(5xx/网络异常无状态码)按抖动保留待重试
 * @param {number} [httpStatus] - HTTP响应状态码, fetch网络异常时undefined
 * @returns {boolean} 判定凭证已永久失效时true
 */
function isPermanentAuthFailure(httpStatus) {
  return httpStatus === 400 || httpStatus === 401 || httpStatus === 403;
}

/**
 * 登录接管门控: 同一access token只接管一次(接管即启动刷新循环与连接器,
 * 重复接管=反复重启sidecar), 且刷新失败冷却期内不接管——Web端localStorage
 * 未感知失效, 冷却内置空accessToken会形成1.5s振荡(双卡闪烁根因)
 * @param {string} token - Web端localStorage捕获的access token
 * @param {string} lastCaptured - 上次已接管的token(''表示从未接管)
 * @param {number} nowMs - 当前时刻(毫秒)
 * @param {number} cooldownUntilMs - 刷新冷却截止时刻(毫秒)
 * @returns {boolean} 允许接管时true
 */
function shouldCaptureWebToken(token, lastCaptured, nowMs, cooldownUntilMs) {
  if (!token || token === lastCaptured) return false; // 空/重复token不接管
  if (nowMs < cooldownUntilMs) return false;          // 冷却期内不接管(振荡防护)
  return true;
}

module.exports = { tokenExpired, shouldAttemptRefresh, isPermanentAuthFailure, shouldCaptureWebToken };
