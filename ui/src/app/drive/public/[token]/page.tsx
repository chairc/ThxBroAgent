// Copyright 2026 ThxBro Contributors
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
