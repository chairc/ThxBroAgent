/**
 * 会话级聊天模型选择状态
 *
 * 以会话ID为键读写 localStorage: 切换会话按新键回填,
 * 选择变化即持久化, 供发送时携带 `model_id`。
 */
import { useCallback, useState } from 'react'
import { readModelChoice, writeModelChoice } from '@/lib/chat/model-selection'

export function useChatModelSelection(sessionId: string): {
  modelId: string | null
  setModelId: (modelId: string | null) => void
} {
  const [modelId, setModelIdState] = useState<string | null>(() => readModelChoice(sessionId))
  // 会话切换: 渲染期同步回填, 避免 effect 级联渲染; 本地无记录时回落到默认(不携带 model_id)
  const [prevSessionId, setPrevSessionId] = useState(sessionId)
  if (sessionId !== prevSessionId) {
    setPrevSessionId(sessionId)
    setModelIdState(readModelChoice(sessionId))
  }

  const setModelId = useCallback(
    (next: string | null) => {
      setModelIdState(next)
      writeModelChoice(sessionId, next)
    },
    [sessionId],
  )

  return { modelId, setModelId }
}
