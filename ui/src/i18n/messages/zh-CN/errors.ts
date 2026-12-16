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
 * 错误提示文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const errors = {
  'errors.timeout': '请求超时',
  'errors.network': '网络连接失败，请检查网络设置',
  'errors.sessionExpired': '登录已过期，请重新登录',
  'errors.unknown': '未知错误',
  'errors.requestFailed': '请求失败',
  'errors.emptyResponse': '响应体为空',
  'errors.streamRead': '读取流失败',
  'errors.sseParse': '解析 SSE 数据失败: {detail}',
  'errors.downloadFailed': '下载失败: {detail}',
  'errors.sseStreamEnded': 'SSE 流已结束',
  'errors.sseConnectFailed': 'SSE 连接失败',
  'errors.chatStreamStartFailed': '启动聊天流失败',
} as const
