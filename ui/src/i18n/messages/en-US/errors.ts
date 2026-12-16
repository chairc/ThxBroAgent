// Copyright 2026 ThxBro Contributors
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
 * 错误提示文案(通用)
 *
 * 这里的文案既用于 React 组件, 也用于 `lib/api/fetch.ts` 这类非组件代码,
 * 因此键名保持稳定, 源语言一律为英文。
 */
export const errors = {
  'errors.timeout': 'Request timed out',
  'errors.network': 'Network connection failed. Check your network settings.',
  'errors.sessionExpired': 'Your session has expired. Please sign in again.',
  'errors.unknown': 'Unknown error',
  'errors.requestFailed': 'Request failed',
  'errors.emptyResponse': 'Empty response body',
  'errors.streamRead': 'Failed to read the response stream',
  'errors.sseParse': 'Failed to parse SSE data: {detail}',
  'errors.downloadFailed': 'Download failed: {detail}',
  'errors.sseStreamEnded': 'The SSE stream has ended',
  'errors.sseConnectFailed': 'Failed to connect the SSE stream',
  'errors.chatStreamStartFailed': 'Failed to start the chat stream',
} as const
