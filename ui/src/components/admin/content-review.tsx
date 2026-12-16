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

import { useMemo, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'
import { SkillReviewQueue } from './skill-review-queue'

/** 内容审核左侧分类 */
type ContentReviewTabKey = 'skills'

/** 左侧竖向标签页配置(新增审核类型时在此追加) */
const CONTENT_REVIEW_TABS: {
  value: ContentReviewTabKey
  labelKey: MessageKey
  hintKey: MessageKey
  icon: AdminSectionTab<ContentReviewTabKey>['icon']
}[] = [
  {
    value: 'skills',
    labelKey: 'admin.skills.contentReview.tab.skills.label',
    hintKey: 'admin.skills.contentReview.tab.skills.hint',
    icon: ShieldCheck,
  },
]

/**
 * 内容审核视图: 左侧竖向标签承载各类内容审核
 *
 * 目前仅技能审核; 布局与服务管理、技能管理、通用配置共用 AdminSectionLayout,
 * 后续新增审核类型时在 CONTENT_REVIEW_TABS 追加标签即可。
 */
export function ContentReview() {
  const { t } = useI18n()
  const [activeTab, setActiveTab] = useState<ContentReviewTabKey>('skills')
  const tabs = useMemo<AdminSectionTab<ContentReviewTabKey>[]>(
    () =>
      CONTENT_REVIEW_TABS.map((tab) => ({
        value: tab.value,
        label: t(tab.labelKey),
        hint: t(tab.hintKey),
        icon: tab.icon,
      })),
    [t],
  )

  return (
    <AdminSectionLayout
      ariaLabel={t('admin.skills.contentReview.aria.tabs')}
      tabs={tabs}
      value={activeTab}
      onChange={setActiveTab}
    >
      {activeTab === 'skills' && <SkillReviewQueue />}
    </AdminSectionLayout>
  )
}
