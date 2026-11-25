/**
 * 复制文本到剪贴板
 *
 * 优先 Clipboard API；非安全上下文（内网 http 访问）下该 API 不可用，
 * 回退到隐藏 textarea + execCommand，避免复制按钮在内网环境静默失效。
 */
export async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 落入下方回退分支
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}
