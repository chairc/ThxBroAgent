'use client'

import { useParams } from 'next/navigation'
import { PublicShareView } from '@/components/library/public-share-view'

/**
 * 外链公开页
 *
 * 路由: /drive/public/[token]，无需登录，令牌即凭证。
 */
export default function PublicSharePage() {
  const params = useParams<{ token: string }>()
  const token = typeof params?.token === 'string' ? params.token : ''
  return <PublicShareView token={token} />
}
