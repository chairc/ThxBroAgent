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

'use client'

import {useCallback, useRef, useState, type CSSProperties} from 'react'
import {useRouter} from 'next/navigation'
import {ChatHeader} from '@/components/chat/chat-header'
import {ChatInput, type ChatInputRef} from '@/components/chat/chat-input'
import {ModelPicker} from '@/components/chat/model-picker'
import {SuggestedQuestions} from '@/components/chat/suggested-questions'
import {sessionApi} from '@/lib/api/session'
import {useSessions} from '@/hooks/use-sessions'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useAssetPermission} from '@/hooks/use-asset-permission'
import {AssetNoPermission, AssetReadonlyHint} from '@/components/asset-permission-gate'
import {writeModelChoice} from '@/lib/chat/model-selection'
import type {LocalScopePrefs} from '@/lib/local/local-scope'
import type {FileInfo} from '@/lib/api/types'
import {useAppSettings} from '@/providers/app-settings-provider'
import {useMotion} from '@/providers/motion-provider'
import {useI18n} from '@/i18n/provider'
import {toast} from 'sonner'

export default function Page() {
  const {app_name: appName} = useAppSettings()
  const {enabled: motionEnabled} = useMotion()
  const uiFeatures = useUiFeatures()
  const {t} = useI18n()
  const router = useRouter()
  const {refresh, prependSession} = useSessions()
  const {canRead: canReadTask, canWrite: canWriteTask} = useAssetPermission(
    'asset.task.read',
    'asset.task.write',
  )
  // 新建任务页预选知识库挂载属于知识库写操作: 仅写码可用时提交
  const {canWrite: canWriteKnowledge} = useAssetPermission(
    'asset.library.knowledge.read',
    'asset.library.knowledge.write',
  )
  const chatInputRef = useRef<ChatInputRef>(null)
  const [sending, setSending] = useState(false)
  /** 新建任务时选择的模型; 建会话后写入该会话的本地记忆, 首条消息即携带 */
  const [modelId, setModelId] = useState<string | null>(null)
  /** 发起前预选的知识库挂载(空=全部启用库), 建会话后写入该会话挂载 */
  const [kbIds, setKbIds] = useState<string[]>([])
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

  /** 无可用模型: 请求打开设置-自定义模型 */
  const handleConfigureModels = useCallback(() => {
    window.dispatchEvent(new CustomEvent('app:open-settings', { detail: { section: 'customModel' } }))
  }, [])

  const handleSend = async (message: string, files: FileInfo[], localPrefs?: LocalScopePrefs, skillIds?: string[]) => {
    if (!canWriteTask) return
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

      // 2. 新建任务时选择的模型写入该会话的本地记忆, 详情页首条消息即携带
      if (uiFeatures.model_chat_selector && modelId) {
        writeModelChoice(sessionId, modelId)
      }

      // 2. 应用发起前预选的知识库挂载(空=全部启用库, 无需额外调用)
      //    失败不阻塞发起: 会话按默认范围继续
      if (kbIds.length > 0 && canWriteKnowledge) {
        try {
          await sessionApi.updateKnowledge(sessionId, kbIds)
        } catch (error) {
          const kbError = error instanceof Error ? error.message : t('chat.input.kbUpdateFailed')
          toast.error(kbError)
        }
      }

      // 3. REST 主动拉取一次列表对账(刷新乐观条目为服务器数据),
      //    不 await: 刷新与跳转并行,避免阻塞导航
      void refresh()

      // 4. 将消息数据编码到 URL，在详情页发送
      //    localPrefs为发起前确认的本机作用域(Y2: 首页选择随首条消息提交)
      const attachments = files.map((file) => file.id)
      const payload = JSON.stringify({ message, attachments, localPrefs, skillIds })
      // 使用 Base64 编码避免 URL 特殊字符问题
      const encoded = btoa(encodeURIComponent(payload))

      // 5. 跳转到详情页，携带编码后的初始消息
      //    注意: 不重置creatingRef,因为页面即将卸载,锁随组件销毁失效
      router.push(`/sessions/${sessionId}?init=${encoded}`)

    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : t('nav.sessions.createFailed')
      toast.error(errorMessage)
      creatingRef.current = false
      setSending(false)
      throw error
    }
  }

  if (!canReadTask) {
    return <AssetNoPermission />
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
              {t('common.home.greeting', { app: appName })}
            </h1>
            <p
              className={`mx-auto max-w-[560px] text-pretty text-sm leading-relaxed text-muted-foreground sm:mx-0 sm:text-base ${motionEnabled ? 'motion-fade-up' : ''}`}
              style={{'--motion-index': '1'} as CSSProperties}
            >
              {t('common.home.subtitle')}
            </p>
          </div>
          {!canWriteTask && <AssetReadonlyHint className="mb-4" />}
          {/* 对话框 */}
          <ChatInput
            ref={chatInputRef}
            className={`mb-4 sm:mb-6 ${motionEnabled ? 'motion-fade-up' : ''}`}
            style={{'--motion-index': '2'} as CSSProperties}
            onSend={handleSend}
            disabled={sending || !canWriteTask}
            modelPicker={
              uiFeatures.model_chat_selector ? (
                <ModelPicker
                  value={modelId}
                  onChange={setModelId}
                  onConfigure={handleConfigureModels}
                />
              ) : undefined
            }
            kbIds={kbIds}
            onKbIdsChange={setKbIds}
          />
          {/* 推荐对话内容(写入口: 仅写码可用时展示) */}
          {canWriteTask && (
            <SuggestedQuestions
              className={motionEnabled ? 'motion-fade-up' : undefined}
              style={{'--motion-index': '3'} as CSSProperties}
              onQuestionClick={handleQuestionClick}
            />
          )}
        </div>
      </div>
    </div>
  )
}
