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
 * 目录授权生效观测纯决策(AJ轮0.3.32)
 *
 * 背景(会话69a973ec实证): "选择本地文件夹"授权后, 连接器WSS处于离线
 * 重连窗口时set_dirs热更新的dirs_changed上行丢失, 云端在线表暂无新目录;
 * 原轮询超时静默收敛——用户误以为已选定, 实际工作空间仍为"全部授权目录",
 * 会话未绑定目录(Agent亦无从得知具体文件夹)。
 *
 * 决策语义:
 * - granted: 节点在线且授权列表含目标目录(可信生效, 唯一选定依据)
 * - timeout: 观察窗口耗尽仍未生效(显式告知, 不再静默)
 * - waiting: 窗口内继续观察
 * 注意: 目录在列表但节点离线≠生效(在线表心跳过期即整表不可信), 判waiting。
 */

/** 授权生效观察窗口(毫秒): 覆盖sidecar断线重连退避上限(60s) */
export const DIR_AUTH_WATCH_TIMEOUT_MS = 60_000

export type DirAuthWatchOutcome = 'granted' | 'waiting' | 'timeout'

/**
 * 判定单轮授权生效探测结果
 * @param input.online 节点在线状态(/sessions/local-node)
 * @param input.authorizedDirs 在线表授权目录清单
 * @param input.dir 本次授权选定的目录
 * @param input.elapsedMs 自观察起始的耗时(毫秒)
 * @param input.timeoutMs 观察窗口(默认60s)
 */
export function resolveDirAuthWatch(input: {
  online: boolean
  authorizedDirs: string[]
  dir: string
  elapsedMs: number
  timeoutMs?: number
}): DirAuthWatchOutcome {
  const { online, authorizedDirs, dir, elapsedMs } = input
  const timeoutMs = input.timeoutMs ?? DIR_AUTH_WATCH_TIMEOUT_MS
  if (online && authorizedDirs.includes(dir)) return 'granted'
  return elapsedMs >= timeoutMs ? 'timeout' : 'waiting'
}
