'use client'

import { Sparkles } from 'lucide-react'
import { Switch } from '@/components/ui/switch'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'

/**
 * 动效开关(单行 Switch)
 *
 * 开=强制播放, 关=强制关闭; 首次使用仍按「跟随系统」判断,
 * 系统开启「减少动态效果」时默认关闭, 用户手动打开后覆盖系统设置。
 */
export function MotionToggle({ className }: { className?: string }) {
  const { preference, setPreference } = useMotion()
  const { t } = useI18n()
  const checked = preference !== 'off'

  return (
    <div
      className={cn(
        'flex items-center justify-between gap-3 rounded-sm px-2 py-1.5 text-sm',
        className,
      )}
    >
      <span className="flex items-center gap-2">
        <Sparkles className="size-4 shrink-0" />
        {t('nav.motion.toggle')}
      </span>
      <Switch
        checked={checked}
        onCheckedChange={(next) => setPreference(next ? 'on' : 'off')}
        aria-label={t('nav.motion.toggle')}
      />
    </div>
  )
}
