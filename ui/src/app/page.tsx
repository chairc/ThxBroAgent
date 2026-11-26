'use client'

import {useRef, useState, type CSSProperties} from 'react'
import {useRouter} from 'next/navigation'
import {ChatHeader} from '@/components/chat/chat-header'
import {ChatInput, type ChatInputRef} from '@/components/chat/chat-input'
import {SuggestedQuestions} from '@/components/chat/suggested-questions'
import {sessionApi} from '@/lib/api/session'
import {useSessions} from '@/hooks/use-sessions'
import type {LocalScopePrefs} from '@/lib/local-scope'
import type {FileInfo} from '@/lib/api/types'
import {useAppSettings} from '@/providers/app-settings-provider'
import {useMotion} from '@/providers/motion-provider'
import {toast} from 'sonner'

export default function Page() {
  const {app_name: appName} = useAppSettings()
  const {enabled: motionEnabled} = useMotion()
  const router = useRouter()
  const {refresh, prependSession} = useSessions()
  const chatInputRef = useRef<ChatInputRef>(null)
  const [sending, setSending] = useState(false)
  /**
   * 创建会话锁(同步ref,防止React异步状态更新窗口期重复创建)
   *
   * 问题: useState的setSending是异步的,快速连续点击时第二次点击可能在
   * state更新前就通过if(sending)检查,导致创建多个空会话。
   * ref赋值是同步的,第一次点击立即锁定,彻底消除竞态。
   */
  const creatingRef = useRef(false)

  const handleQuestionClick = (question: string) => {
    chatInputRef.current?.setInputText(question)
  }

  const handleSend = async (message: string, files: FileInfo[], localPrefs?: LocalScopePrefs, skillIds?: string[]) => {
    // 同步锁: ref检查在函数入口立即生效,不受React批处理延迟影响
    if (creatingRef.current) return
    creatingRef.current = true
    setSending(true)

    try {
      // 1. 创建新会话
      const session = await sessionApi.createSession()
      const sessionId = session.session_id

      // P7.1: 乐观插入侧边栏 —— 创建返回即置顶显示,不等REST/SSE对账
      prependSession(session)

      // 2. REST 主动拉取一次列表对账(刷新乐观条目为服务器数据),
      //    不 await: 刷新与跳转并行,避免阻塞导航
      void refresh()

      // 3. 将消息数据编码到 URL，在详情页发送
      //    localPrefs为发起前确认的本机作用域(Y2: 首页选择随首条消息提交)
      const attachments = files.map((file) => file.id)
      const payload = JSON.stringify({ message, attachments, localPrefs, skillIds })
      // 使用 Base64 编码避免 URL 特殊字符问题
      const encoded = btoa(encodeURIComponent(payload))

      // 4. 跳转到详情页，携带编码后的初始消息
      //    注意: 不重置creatingRef,因为页面即将卸载,锁随组件销毁失效
      router.push(`/sessions/${sessionId}?init=${encoded}`)

    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : '创建会话失败'
      toast.error(errorMessage)
      creatingRef.current = false
      setSending(false)
      throw error
    }
  }

  return (
    <div className="h-full flex flex-col">
      {/* 顶部header */}
      <ChatHeader/>
      {/* 中间对话框 - 垂直居中，视觉上移一个导航栏高度 */}
      <div className="flex-1 flex items-center justify-center px-4 py-6 sm:py-8 -mt-12 sm:-mt-16">
        <div className="w-full max-w-full sm:max-w-[768px] sm:min-w-[390px] mx-auto">
          {/* 对话提示内容 */}
          <div className="mb-4 space-y-2 text-center sm:mb-6 sm:text-left">
            <h1
              className={`text-balance text-[26px] font-semibold tracking-tight text-foreground sm:text-[34px] ${motionEnabled ? 'motion-fade-up' : ''}`}
              style={{'--motion-index': '0'} as CSSProperties}
            >
              您好，我是{appName}
            </h1>
            <p
              className={`mx-auto max-w-[560px] text-pretty text-sm leading-relaxed text-muted-foreground sm:mx-0 sm:text-base ${motionEnabled ? 'motion-fade-up' : ''}`}
              style={{'--motion-index': '1'} as CSSProperties}
            >
              我可以帮您完成各种任务，也能自动执行工作流。今天想让我为您做些什么？
            </p>
          </div>
          {/* 对话框 */}
          <ChatInput
            ref={chatInputRef}
            className={`mb-4 sm:mb-6 ${motionEnabled ? 'motion-fade-up' : ''}`}
            style={{'--motion-index': '2'} as CSSProperties}
            onSend={handleSend}
            disabled={sending}
          />
          {/* 推荐对话内容 */}
          <SuggestedQuestions
            className={motionEnabled ? 'motion-fade-up' : undefined}
            style={{'--motion-index': '3'} as CSSProperties}
            onQuestionClick={handleQuestionClick}
          />
        </div>
      </div>
    </div>
  )
}
