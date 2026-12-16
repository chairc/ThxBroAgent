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

import { useCallback, useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { getApiBaseUrl } from '@/lib/api/fetch'
import { cn, formatFileSize } from '@/lib/utils'

type PublicMeta = {
  name: string
  extension: string
  mime_type: string
  size_bytes: number
  updated_at: string
  has_password: boolean
}

/**
 * 外链公开查看页
 *
 * 令牌即凭证；仅展示文件名、大小与下载入口，不泄露归属与内部路径。
 */
export function PublicShareView({ token }: Readonly<{ token: string }>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [meta, setMeta] = useState<PublicMeta | null>(null)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = useCallback(
    async (withPassword = '') => {
      setLoading(true)
      setError('')
      try {
        const query = withPassword
          ? `?password=${encodeURIComponent(withPassword)}`
          : ''
        const response = await fetch(
          `${getApiBaseUrl()}/drive/public/${encodeURIComponent(token)}${query}`
        )
        const payload = await response.json()
        if (!response.ok || payload.code !== 200) {
          throw new Error(payload.msg || t('library.public.invalid'))
        }
        setMeta(payload.data as PublicMeta)
      } catch (err) {
        setMeta(null)
        setError(err instanceof Error ? err.message : t('library.public.invalid'))
      } finally {
        setLoading(false)
      }
    },
    [token, t]
  )

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入公开页时拉取外链元信息
    void load()
  }, [load])

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-lg flex-col justify-center gap-4 p-6">
      <h1 className="text-xl font-semibold">{t('library.public.title')}</h1>
      {loading && <p className="text-sm text-muted-foreground">{t('library.common.loading')}</p>}
      {!loading && error && <p className="text-sm text-destructive">{error}</p>}

      {!loading && meta && (
        <div
          className={cn(
            'space-y-4 rounded-lg border p-4',
            motionEnabled && 'motion-fade-up'
          )}
        >
          <div>
            <p className="break-all text-sm font-medium">{meta.name}</p>
            <p className="text-xs text-muted-foreground">
              {meta.extension || t('library.common.file')} · {formatFileSize(meta.size_bytes)}
            </p>
          </div>

          {meta.has_password && (
            <div className="space-y-1.5">
              <Label htmlFor="drive-public-password">{t('library.public.password')}</Label>
              <div className="flex gap-2">
                <Input
                  id="drive-public-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <Button onClick={() => void load(password)} disabled={!password}>
                  {t('library.public.verify')}
                </Button>
              </div>
            </div>
          )}

          {meta && !error && (!meta.has_password || password) && (
            <Button asChild>
              <a
                href={`${getApiBaseUrl()}/drive/public/${encodeURIComponent(token)}/download${
                  password ? `?password=${encodeURIComponent(password)}` : ''
                }`}
                target="_blank"
                rel="noreferrer"
              >
                <Download className="size-4" />
                {t('library.public.download')}
              </a>
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
