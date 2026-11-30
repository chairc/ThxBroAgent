'use client'

import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import {
  ChevronDown,
} from 'lucide-react'
import {
  Children,
  isValidElement,
  useRef,
  useState,
  useEffect,
  type ReactNode,
} from 'react'

type SelectProps = Readonly<{
  value: string
  onValueChange: (value: string) => void
  children?: ReactNode
  className?: string
}>

type SelectTriggerProps = Readonly<{
  className?: string
  children?: ReactNode
  onClick?: () => void
}>

type SelectContentProps = Readonly<{
  children?: ReactNode
  className?: string
}>

type SelectItemProps = Readonly<{
  value: string
  children?: ReactNode
  className?: string
  onClick?: () => void
}>

/**
 * 读取 React 元素的 displayName，用于识别 Select 的子组件角色
 *
 * Args:
 *   node: 待检查的子节点
 *
 * Returns:
 *   元素的 displayName；非元素或宿主标签返回 undefined
 */
function getDisplayName(node: ReactNode): string | undefined {
  if (!isValidElement(node) || typeof node.type === 'string') return undefined
  return (node.type as unknown as { displayName?: string }).displayName
}

export function Select({ onValueChange, children, className }: SelectProps) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  // 点击外部关闭
  useEffect(() => {
    if (!open) return
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const items = Children.toArray(children)
  const trigger = items.find((child) => getDisplayName(child) === 'SelectTrigger')
  const content = items.find((child) => getDisplayName(child) === 'SelectContent')
  const contentChildren = isValidElement<{ children?: ReactNode }>(content)
    ? content.props.children
    : undefined

  return (
    <div ref={ref} className={cn('relative', className)}>
      {trigger && (
        <div onClick={() => setOpen(!open)}>
          {trigger}
        </div>
      )}
      {open && content && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover text-popover-foreground shadow-md">
          <div className="p-1">
            {contentChildren && (
              <SelectItemWrapper onSelect={(val: string) => {
                onValueChange(val)
                setOpen(false)
              }}>
                {contentChildren}
              </SelectItemWrapper>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function SelectItemWrapper({ children, onSelect }: { children: ReactNode; onSelect: (v: string) => void }) {
  return (
    <>
      {Children.toArray(children).map((child, i) => {
        if (!isValidElement<{ value: string }>(child) || getDisplayName(child) !== 'SelectItem') {
          return child
        }
        const itemValue = child.props.value
        return (
          <div
            key={itemValue ?? i}
            onClick={() => onSelect(itemValue)}
          >
            {child}
          </div>
        )
      })}
    </>
  )
}

export function SelectTrigger({ className, children, onClick }: SelectTriggerProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex h-10 w-full items-center justify-between rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50',
        className,
      )}
    >
      {children}
      <ChevronDown className="h-4 w-4 opacity-50" />
    </button>
  )
}
SelectTrigger.displayName = 'SelectTrigger'

export function SelectContent({ children, className }: SelectContentProps) {
  return <div className={className}>{children}</div>
}
SelectContent.displayName = 'SelectContent'

export function SelectItem({ children, className }: SelectItemProps) {
  return (
    <div
      className={cn(
        'relative flex w-full cursor-pointer select-none items-center rounded-sm px-3 py-2 text-sm outline-none hover:bg-accent hover:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
        className,
      )}
    >
      {children}
    </div>
  )
}
SelectItem.displayName = 'SelectItem'

export function SelectValue({ placeholder }: { placeholder?: string }) {
  const { t } = useI18n()
  return <span className="text-muted-foreground">{placeholder || t('ui.select.placeholder')}</span>
}