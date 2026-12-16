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

import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import {
  ChevronDown,
} from 'lucide-react'
import {
  Children,
  cloneElement,
  createContext,
  isValidElement,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  useEffect,
  type CSSProperties,
  type ReactElement,
  type ReactNode,
} from 'react'
import { createPortal } from 'react-dom'

type SelectProps = Readonly<{
  value: string
  onValueChange: (value: string) => void
  children?: ReactNode
  className?: string
}>

type SelectTriggerProps = Readonly<{
  id?: string
  className?: string
  children?: ReactNode
  onClick?: () => void
  disabled?: boolean
  ariaLabel?: string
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
  disabled?: boolean
  active?: boolean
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

/**
 * 找到当前取值对应的选项文案
 *
 * Args:
 *   children: SelectContent 的子节点（未挂载也可读取 props）
 *   value: 当前取值
 *
 * Returns:
 *   匹配的 SelectItem 子节点内容；未匹配返回 null
 */
function findSelectedLabel(children: ReactNode, value: string): ReactNode {
  let label: ReactNode = null
  Children.forEach(children, (child) => {
    if (label !== null) return
    if (!isValidElement<{ value?: string; children?: ReactNode }>(child)) return
    if (getDisplayName(child) === 'SelectItem' && child.props.value === value) {
      label = child.props.children
    }
  })
  return label
}

/** 当前选中项文案（供 SelectValue 在收起态展示） */
const SelectLabelContext = createContext<ReactNode>(null)

export function Select({ value, onValueChange, children, className }: SelectProps) {
  const [open, setOpen] = useState(false)
  const [popupStyle, setPopupStyle] = useState<CSSProperties | null>(null)
  const rootRef = useRef<HTMLDivElement>(null)
  const popupRef = useRef<HTMLDivElement>(null)

  /**
   * 以触发器为基准计算弹层 fixed 坐标
   *
   * 弹层挂载到 body 并脱离文档流, 避免撑高可滚动容器导致右侧出现滚动条;
   * 下方空间不足时自动向上展开。
   */
  const updatePopupPosition = useCallback(() => {
    const el = rootRef.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    const gap = 4
    const maxHeight = 288
    const viewportWidth = window.innerWidth
    const viewportHeight = window.innerHeight
    const spaceBelow = viewportHeight - rect.bottom - gap
    const spaceAbove = rect.top - gap
    const openAbove = spaceBelow < 160 && spaceAbove > spaceBelow
    const availableHeight = Math.max(
      Math.min(maxHeight, openAbove ? spaceAbove : spaceBelow),
      80,
    )
    const left = Math.max(8, Math.min(rect.left, viewportWidth - rect.width - 8))

    setPopupStyle({
      position: 'fixed',
      left,
      top: openAbove ? undefined : rect.bottom + gap,
      bottom: openAbove ? viewportHeight - rect.top + gap : undefined,
      minWidth: rect.width,
      maxWidth: viewportWidth - 16,
      maxHeight: availableHeight,
      // 弹层挂在 body 上: Radix Dialog 打开时会把 body 置为 pointer-events:none,
      // 需显式恢复, 否则抽屉内的下拉项无法点击
      pointerEvents: 'auto',
    })
  }, [])

  // 点击外部关闭(弹层经 Portal 挂到 body, 需同时排除弹层内部)
  useEffect(() => {
    if (!open) return
    const handler = (e: MouseEvent) => {
      const target = e.target as Node
      if (rootRef.current?.contains(target) || popupRef.current?.contains(target)) return
      setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  // 打开期间页面滚动/窗口尺寸变化时保持弹层贴合触发器
  useEffect(() => {
    if (!open) return
    const handler = (e: Event) => {
      // 弹层内部滚动不改变触发器位置, 无需重算
      if (popupRef.current?.contains(e.target as Node)) return
      updatePopupPosition()
    }
    window.addEventListener('scroll', handler, true)
    window.addEventListener('resize', handler)
    return () => {
      window.removeEventListener('scroll', handler, true)
      window.removeEventListener('resize', handler)
    }
  }, [open, updatePopupPosition])

  const items = Children.toArray(children)
  const trigger = items.find((child) => getDisplayName(child) === 'SelectTrigger')
  const content = items.find((child) => getDisplayName(child) === 'SelectContent')
  const contentChildren = isValidElement<{ children?: ReactNode }>(content)
    ? content.props.children
    : undefined
  /** 收起态展示：当前取值对应的选项文案，供内部 SelectValue 读取 */
  const activeLabel = useMemo(
    () => findSelectedLabel(contentChildren, value),
    [contentChildren, value],
  )

  const handleTriggerClick = () => {
    if (open) {
      setOpen(false)
      return
    }
    updatePopupPosition()
    setOpen(true)
  }

  return (
    <>
      <div ref={rootRef} className={cn('relative', className)}>
        {trigger && (
          <SelectLabelContext.Provider value={activeLabel}>
            <div onClick={handleTriggerClick}>
              {trigger}
            </div>
          </SelectLabelContext.Provider>
        )}
      </div>
      {open &&
        content &&
        popupStyle &&
        createPortal(
          <div
            ref={popupRef}
            data-slot="select-content"
            style={popupStyle}
            className="z-[120] overflow-y-auto rounded-lg border bg-popover text-popover-foreground shadow-lg"
          >
            <div className="p-1">
              {contentChildren && (
                <SelectItemWrapper
                  activeValue={value}
                  onSelect={(val: string) => {
                    onValueChange(val)
                    setOpen(false)
                  }}
                >
                  {contentChildren}
                </SelectItemWrapper>
              )}
            </div>
          </div>,
          document.body,
        )}
    </>
  )
}

function SelectItemWrapper({
  children,
  onSelect,
  activeValue,
}: {
  children: ReactNode
  onSelect: (v: string) => void
  activeValue: string
}) {
  return (
    <>
      {Children.toArray(children).map((child, i) => {
        if (
          !isValidElement<{ value: string; disabled?: boolean }>(child) ||
          getDisplayName(child) !== 'SelectItem'
        ) {
          return child
        }
        const itemValue = child.props.value
        const disabled = child.props.disabled
        return (
          <div
            key={itemValue ?? i}
            onClick={() => {
              if (!disabled) onSelect(itemValue)
            }}
          >
            {cloneElement(child as ReactElement<SelectItemProps>, {
              active: itemValue === activeValue,
            })}
          </div>
        )
      })}
    </>
  )
}

export function SelectTrigger({
  id,
  className,
  children,
  onClick,
  disabled,
  ariaLabel,
}: SelectTriggerProps) {
  return (
    <button
      id={id}
      type="button"
      aria-label={ariaLabel}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        'flex h-10 w-full cursor-pointer items-center justify-between gap-2 rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50',
        className,
      )}
    >
      {children}
      <ChevronDown className="h-4 w-4 shrink-0 opacity-50" />
    </button>
  )
}
SelectTrigger.displayName = 'SelectTrigger'

export function SelectContent({ children, className }: SelectContentProps) {
  return <div className={className}>{children}</div>
}
SelectContent.displayName = 'SelectContent'

export function SelectItem({ children, className, disabled, active }: SelectItemProps) {
  return (
    <div
      data-active={active || undefined}
      data-disabled={disabled || undefined}
      className={cn(
        'relative flex w-full cursor-pointer select-none items-center rounded-md px-3 py-2 text-sm outline-none transition-colors hover:bg-accent hover:text-accent-foreground data-[active=true]:bg-accent data-[active=true]:font-medium data-[active=true]:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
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
  const selectedLabel = useContext(SelectLabelContext)
  return (
    <span className="truncate text-muted-foreground">
      {selectedLabel ?? placeholder ?? t('ui.select.placeholder')}
    </span>
  )
}