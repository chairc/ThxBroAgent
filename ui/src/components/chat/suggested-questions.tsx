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