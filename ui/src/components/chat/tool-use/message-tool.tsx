'use client'

import { MessageSquare } from 'lucide-react'

export type MessageToolProps = Readonly<{
  label: string
  onClick?: () => void
}>

/**
 * message_notify_user / message_ask_user 简报渲染
 *
 * 气泡化样式(会话b12c0b40体验回归): 裸灰字文本混在工具卡片中不显眼,
 * 用户视角"LLM未输出就调用工具"。升级为带图标+浅底的对话气泡样式,
 * 与工具徽章形成视觉区分,执行中与历史回放均可一眼识别"这是agent在说话"。
 * (新会话后端已将简报转为MessageEvent气泡,此处主要兜底历史会话回放)
 */
export function MessageTool({ label }: MessageToolProps) {
  return (
    <div className="flex gap-2 items-start bg-muted border border-border rounded-lg px-3 py-2 min-w-0">
      <MessageSquare size={14} className="text-muted-foreground flex-shrink-0 mt-0.5" />
      <p className="text-foreground text-sm min-w-0 whitespace-pre-wrap break-words">{label}</p>
    </div>
  )
}
