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
 * A2A 入站调用示例的鉴权头生成
 *
 * 三种凭证类型的 HTTP 鉴权方式不同，示例必须与所选类型一致，
 * 否则调用方照抄 Bearer 示例会得到必然失败的 401。
 */
export type InboundAuthScheme = 'bearer' | 'api_key' | 'hmac'

export function buildInboundAuthHeaderLines(
  scheme: InboundAuthScheme,
  tokenPlaceholder = '<key_id>.<secret>',
): string[] {
  if (scheme === 'api_key') {
    return [`-H 'X-API-Key: ${tokenPlaceholder}'`]
  }
  if (scheme === 'hmac') {
    return [
      `-H 'X-A2A-Key-Id: <key_id>'`,
      `-H 'X-A2A-Signature: <hex(hmac_sha256(sha256(secret), timestamp + ".POST" + path + "." + sha256(body)))>'`,
      `-H 'X-A2A-Timestamp: <unix_ts>'`,
    ]
  }
  return [`-H 'Authorization: Bearer ${tokenPlaceholder}'`]
}
