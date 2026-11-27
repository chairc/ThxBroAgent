'use client'

import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'
import { SkillReviewQueue } from './skill-review-queue'

/** 内容审核左侧分类 */
type ContentReviewTabKey = 'skills'

/** 左侧竖向标签页配置(新增审核类型时在此追加) */
const CONTENT_REVIEW_TABS: AdminSectionTab<ContentReviewTabKey>[] = [
  {
    value: 'skills',
    label: '技能审核',
    hint: '属主提交转公开的技能审核队列, 通过后其他用户才可见',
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
  const [activeTab, setActiveTab] = useState<ContentReviewTabKey>('skills')

  return (
    <AdminSectionLayout
      ariaLabel="内容审核分类"
      tabs={CONTENT_REVIEW_TABS}
      value={activeTab}
      onChange={setActiveTab}
    >
      {activeTab === 'skills' && <SkillReviewQueue />}
    </AdminSectionLayout>
  )
}
