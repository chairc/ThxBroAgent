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
