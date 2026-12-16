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
