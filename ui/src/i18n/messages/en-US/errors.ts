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
