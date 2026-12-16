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

import {cn} from '@/lib/utils'
import {Button} from '@/components/ui/button'
import {getSuggestedQuestions} from '@/config/app.config'

type SuggestedQuestionsProps = Readonly<{
  className?: string
  /** 透传到容器的内联样式(入场动效延迟等) */
  style?: React.CSSProperties
  onQuestionClick?: (question: string) => void
}>

export function SuggestedQuestions({className, style, onQuestionClick}: SuggestedQuestionsProps) {
  const handleClick = (question: string) => {
    onQuestionClick?.(question)
  }

  // 按当前界面语言解析推荐问题(语言切换后随组件重渲染更新)
  const questions = getSuggestedQuestions()

  return (
    <div className={cn('flex flex-wrap gap-2 sm:gap-3', className)} style={style}>
      {questions.map((question, index) => (
        <Button
          key={index}
          variant="outline"
          className="motion-lift cursor-pointer text-xs sm:text-sm whitespace-normal break-words"
          onClick={() => handleClick(question)}
        >
          {question}
        </Button>
      ))}
    </div>
  )
}