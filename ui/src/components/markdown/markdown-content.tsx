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

import { useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { cn } from '@/lib/utils'

export type MarkdownContentProps = Readonly<{
  content: string
  className?: string
  /** 弱化变体: 用于思考过程等次要内容(字号 text-xs、颜色 text-muted-foreground) */
  muted?: boolean
}>

/**
 * remark-gfm autolink 对紧跟 CJK 字符的 URL 边界检测不准确，
 * 会将 `https://example.com，后续中文` 整段识别为链接。
 * 在 URL 与相邻 CJK 字符/标点之间插入空格修正边界。
 */
const CJK_RANGES = '\u3000-\u303F\u4E00-\u9FFF\uFF01-\uFF60'
const URL_FOLLOWED_BY_CJK = new RegExp(
  `(https?:\\/\\/[^\\s${CJK_RANGES}]+)([${CJK_RANGES}])`,
  'g',
)

function normalizeAutolinks(text: string): string {
  return text.replace(URL_FOLLOWED_BY_CJK, '$1 $2')
}

/** 根据 muted 变体生成对应的标题样式 */
function getHeadingClasses(muted: boolean): Record<string, string> {
  if (muted) {
    return {
      h1: 'text-sm font-medium mt-3 mb-1.5 first:mt-0 text-muted-foreground',
      h2: 'text-sm font-medium mt-2.5 mb-1 first:mt-0 text-muted-foreground',
      h3: 'text-xs font-medium mt-2 mb-1 first:mt-0 text-muted-foreground',
      h4: 'text-xs font-medium mt-1.5 mb-0.5 first:mt-0 text-muted-foreground',
      h5: 'text-xs font-medium mt-1.5 mb-0.5 first:mt-0 text-muted-foreground',
      h6: 'text-xs font-medium mt-1 mb-0.5 first:mt-0 text-muted-foreground',
    }
  }
  return {
    h1: 'text-lg font-semibold mt-4 mb-2 first:mt-0 text-foreground',
    h2: 'text-base font-semibold mt-3 mb-1.5 first:mt-0 text-foreground',
    h3: 'text-sm font-semibold mt-2.5 mb-1 first:mt-0 text-foreground',
    h4: 'text-sm font-medium mt-2 mb-1 first:mt-0 text-foreground',
    h5: 'text-sm font-medium mt-1.5 mb-0.5 first:mt-0 text-foreground',
    h6: 'text-sm font-medium mt-1 mb-0.5 first:mt-0 text-foreground',
  }
}

/** 根据 muted 变体生成 ReactMarkdown components 配置 */
function createComponents(
  muted: boolean,
): React.ComponentProps<typeof ReactMarkdown>['components'] {
  const headings = getHeadingClasses(muted)
  // 正文样式: muted 用更小更灰的字号,默认用标准字号
  const textClass = muted ? 'text-xs text-muted-foreground' : 'text-sm text-foreground'
  const strongClass = muted
    ? 'font-medium text-muted-foreground'
    : 'font-semibold text-foreground'
  const codeTextClass = muted ? 'text-muted-foreground' : 'text-foreground'
  const blockquoteClass = 'text-muted-foreground'
  const linkClass = muted ? 'text-muted-foreground' : 'text-info-600 dark:text-info-400'

  return {
    h1: ({ className, ...props }) => (
      <h1 className={cn(headings.h1, className)} {...props} />
    ),
    h2: ({ className, ...props }) => (
      <h2 className={cn(headings.h2, className)} {...props} />
    ),
    h3: ({ className, ...props }) => (
      <h3 className={cn(headings.h3, className)} {...props} />
    ),
    h4: ({ className, ...props }) => (
      <h4 className={cn(headings.h4, className)} {...props} />
    ),
    h5: ({ className, ...props }) => (
      <h5 className={cn(headings.h5, className)} {...props} />
    ),
    h6: ({ className, ...props }) => (
      <h6 className={cn(headings.h6, className)} {...props} />
    ),
    p: ({ className, ...props }) => (
      <p className={cn(textClass, 'leading-relaxed mb-2 last:mb-0', className)} {...props} />
    ),
    ul: ({ className, ...props }) => (
      <ul className={cn(textClass, 'list-disc pl-5 mb-2 space-y-0.5', className)} {...props} />
    ),
    ol: ({ className, ...props }) => (
      <ol className={cn(textClass, 'list-decimal pl-5 mb-2 space-y-0.5', className)} {...props} />
    ),
    li: ({ className, ...props }) => (
      <li className={cn('leading-relaxed', className)} {...props} />
    ),
    strong: ({ className, ...props }) => (
      <strong className={cn(strongClass, className)} {...props} />
    ),
    code: ({ className, children, ...props }) => {
      const text = typeof children === 'string' ? children : ''
      const isBlock = text.includes('\n')
      return (
        <code
          className={cn(
            isBlock
              ? `block p-3 rounded-md bg-muted ${codeTextClass} text-xs font-mono overflow-x-auto my-2`
              : `inline px-1.5 py-0.5 rounded bg-muted ${codeTextClass} text-[0.8125em] font-mono`,
            className
          )}
          {...props}
        >
          {children}
        </code>
      )
    },
    pre: ({ className, ...props }) => (
      <pre className={cn('my-2 overflow-x-auto', className)} {...props} />
    ),
    blockquote: ({ className, ...props }) => (
      <blockquote
        className={cn(
          'border-l-4 border-border pl-3 py-0.5 my-2 text-sm italic',
          blockquoteClass,
          className,
        )}
        {...props}
      />
    ),
    // 表格: 外层圆角边框 + 横向滚动, 表头浅底, 行间分隔线 + 悬停高亮
    table: ({ className, ...props }) => (
      <div className="my-3 w-full overflow-x-auto rounded-lg border border-border">
        <table
          className={cn(
            'w-full border-collapse text-left',
            muted ? 'text-xs text-muted-foreground' : 'text-sm text-foreground',
            className,
          )}
          {...props}
        />
      </div>
    ),
    thead: ({ className, ...props }) => (
      <thead className={cn('bg-muted/60', className)} {...props} />
    ),
    tbody: ({ className, ...props }) => (
      <tbody className={cn('divide-y divide-border', className)} {...props} />
    ),
    tr: ({ className, ...props }) => (
      <tr className={cn('transition-colors hover:bg-muted/40', className)} {...props} />
    ),
    th: ({ className, ...props }) => (
      <th
        className={cn(
          'border-b border-border px-3 py-2 align-top font-medium break-words',
          muted ? 'text-muted-foreground' : 'text-foreground',
          className,
        )}
        {...props}
      />
    ),
    td: ({ className, ...props }) => (
      <td className={cn('px-3 py-2 align-top break-words', className)} {...props} />
    ),
    a: ({ className, href, children, ...props }) => {
      // 安全兜底：如果 href 包含 CJK 字符，说明 autolink 仍然误判，降级为纯文本
      if (href && /[\u4E00-\u9FFF\u3000-\u303F\uFF00-\uFFEF]/.test(href)) {
        return <span className={textClass}>{children}</span>
      }
      return (
        <a
          className={cn('text-sm hover:underline', linkClass, className)}
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          {...props}
        >
          {children}
        </a>
      )
    },
  }
}

export function MarkdownContent({ content, className, muted = false }: MarkdownContentProps) {
  const normalized = useMemo(() => normalizeAutolinks(content), [content])
  const components = useMemo(() => createComponents(muted), [muted])

  return (
    <div className={cn('markdown-content break-words', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalized}
      </ReactMarkdown>
    </div>
  )
}
