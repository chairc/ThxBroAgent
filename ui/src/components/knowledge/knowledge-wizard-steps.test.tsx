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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { I18nProvider } from '@/i18n/provider'
import type { KnowledgePreviewChunk, KnowledgePreviewData } from '@/lib/api/types'
import {
  buildChunkConfigSignature,
  buildPreviewPagination,
  decodeDelimiter,
  resolveChunkSummaryLabels,
  resolveIndexSummaryKey,
  resolvePreviewBodyState,
  resolveRetrievalSummaryKey,
  useKnowledgeChunkConfig,
  useKnowledgeChunkPreview,
  type WizardFileItem,
} from './knowledge-wizard-steps'

const mocks = vi.hoisted(() => ({
  previewChunks: vi.fn<(params: Record<string, unknown>) => Promise<KnowledgePreviewData>>(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api/knowledge', () => ({
  knowledgeApi: { previewChunks: mocks.previewChunks },
}))

/** 预览测试源文件 */
const PREVIEW_FILE: WizardFileItem = {
  id: 'a.txt-1',
  filename: 'a.txt',
  content: 'hello',
  encoding: 'text',
  size: 5,
}

/** 生成预览块 */
function makeChunk(seq: number): KnowledgePreviewChunk {
  return { seq, content: `chunk-${seq}`, char_count: 7 }
}

/** I18n Provider 包装 */
function wrapper({ children }: { children: ReactNode }) {
  return <I18nProvider initialLocale="zh-CN">{children}</I18nProvider>
}

describe('knowledge-wizard-steps 纯函数', () => {
  it('decodeDelimiter 仅转换转义的分隔符', () => {
    expect(decodeDelimiter('\\n')).toBe('\n')
    expect(decodeDelimiter('\\t')).toBe('\t')
    expect(decodeDelimiter('\\n\\t')).toBe('\n\t')
    expect(decodeDelimiter('|')).toBe('|')
  })

  it('buildChunkConfigSignature 随关键配置变化', () => {
    const base = {
      chunkMode: 'general' as const,
      parentChildMode: 'paragraph' as const,
      delimiter: '\\n',
      chunkSize: 1024,
      chunkOverlap: 50,
      preprocessRules: ['remove_extra_spaces'],
      effectiveIndexMethod: 'high_quality' as const,
    }
    expect(buildChunkConfigSignature(base)).toBe(
      JSON.stringify([
        'general',
        'paragraph',
        '\\n',
        1024,
        50,
        ['remove_extra_spaces'],
        'high_quality',
      ]),
    )
    expect(buildChunkConfigSignature({ ...base, chunkSize: 2048 })).not.toBe(
      buildChunkConfigSignature(base),
    )
    expect(buildChunkConfigSignature({ ...base, preprocessRules: [] })).not.toBe(
      buildChunkConfigSignature(base),
    )
  })

  it('buildPreviewPagination 按每页 20 块切分', () => {
    expect(buildPreviewPagination([], 1)).toEqual({ pages: 1, pageChunks: [] })
    const chunks = Array.from({ length: 45 }, (_, idx) => makeChunk(idx))
    const first = buildPreviewPagination(chunks, 1)
    expect(first.pages).toBe(3)
    expect(first.pageChunks).toHaveLength(20)
    expect(first.pageChunks[0].seq).toBe(0)
    const last = buildPreviewPagination(chunks, 3)
    expect(last.pageChunks).toHaveLength(5)
    expect(last.pageChunks[0].seq).toBe(40)
  })

  it('resolvePreviewBodyState 按错误、加载、空态、列表顺序判定', () => {
    expect(resolvePreviewBodyState('failed', true, 0)).toBe('error')
    expect(resolvePreviewBodyState('', true, 0)).toBe('loading')
    expect(resolvePreviewBodyState('', false, 0)).toBe('empty')
    expect(resolvePreviewBodyState('', false, 2)).toBe('chunks')
  })

  it('resolveChunkSummaryLabels 区分通用与父子分段', () => {
    expect(resolveChunkSummaryLabels('general', 'paragraph')).toEqual({
      base: 'knowledge.wizard.summary.chunkGeneral',
      suffix: null,
    })
    expect(resolveChunkSummaryLabels('parent_child', 'paragraph')).toEqual({
      base: 'knowledge.wizard.summary.chunkParentChild',
      suffix: 'knowledge.wizard.summary.paragraphSuffix',
    })
    expect(resolveChunkSummaryLabels('parent_child', 'fulltext')).toEqual({
      base: 'knowledge.wizard.summary.chunkParentChild',
      suffix: 'knowledge.wizard.summary.fulltextSuffix',
    })
  })

  it('索引与检索摘要映射正确文案键', () => {
    expect(resolveIndexSummaryKey('economy')).toBe('knowledge.common.index.economy')
    expect(resolveIndexSummaryKey('high_quality')).toBe(
      'knowledge.common.index.highQuality',
    )
    expect(resolveRetrievalSummaryKey('vector')).toBe(
      'knowledge.common.retrieval.vector',
    )
    expect(resolveRetrievalSummaryKey('fulltext')).toBe(
      'knowledge.common.retrieval.fulltext',
    )
    expect(resolveRetrievalSummaryKey('keyword')).toBe(
      'knowledge.common.retrieval.keyword',
    )
    expect(resolveRetrievalSummaryKey('hybrid')).toBe(
      'knowledge.common.retrieval.hybrid',
    )
  })
})

describe('useKnowledgeChunkConfig', () => {
  it('提供默认配置与派生索引/检索方式', () => {
    const { result } = renderHook(() => useKnowledgeChunkConfig())
    expect(result.current.chunkMode).toBe('general')
    expect(result.current.effectiveIndexMethod).toBe('high_quality')
    expect(result.current.effectiveRetrievalMode).toBe('hybrid')

    act(() => {
      result.current.setIndexMethod('economy')
    })
    expect(result.current.effectiveIndexMethod).toBe('economy')
    expect(result.current.effectiveRetrievalMode).toBe('keyword')

    act(() => {
      result.current.setChunkMode('parent_child')
    })
    expect(result.current.effectiveIndexMethod).toBe('high_quality')
    expect(result.current.effectiveRetrievalMode).toBe('hybrid')
  })

  it('切换预处理规则并保持配置签名同步', () => {
    const { result } = renderHook(() => useKnowledgeChunkConfig())
    const before = result.current.configSignature
    act(() => {
      result.current.toggleRule('remove_extra_spaces')
    })
    expect(result.current.preprocessRules).toEqual(['remove_extra_spaces'])
    expect(result.current.configSignature).not.toBe(before)
    act(() => {
      result.current.toggleRule('remove_extra_spaces')
    })
    expect(result.current.preprocessRules).toEqual([])
    expect(result.current.configSignature).toBe(before)
  })
})

describe('useKnowledgeChunkPreview', () => {
  beforeEach(() => {
    mocks.previewChunks.mockReset()
  })

  it('无源文件时不发起预览请求', async () => {
    const { result } = renderHook(
      () => {
        const config = useKnowledgeChunkConfig()
        const preview = useKnowledgeChunkPreview({ previewFile: undefined, config })
        return preview
      },
      { wrapper },
    )
    await act(async () => {
      await result.current.handlePreview()
    })
    expect(mocks.previewChunks).not.toHaveBeenCalled()
  })

  it('按当前配置请求预览并记录签名, 配置变化后标记过期', async () => {
    const data: KnowledgePreviewData = {
      chunks: [makeChunk(0), makeChunk(1)],
      total: 2,
      truncated: true,
    }
    mocks.previewChunks.mockResolvedValue(data)
    const { result } = renderHook(
      () => {
        const config = useKnowledgeChunkConfig()
        const preview = useKnowledgeChunkPreview({ previewFile: PREVIEW_FILE, config })
        return { config, preview }
      },
      { wrapper },
    )

    await act(async () => {
      await result.current.preview.handlePreview()
    })

    expect(mocks.previewChunks).toHaveBeenCalledWith({
      filename: 'a.txt',
      content: 'hello',
      encoding: 'text',
      chunk_mode: 'general',
      parent_child_mode: 'paragraph',
      chunk_delimiter: '\n',
      preprocessing_rules: [],
      chunk_size: 1024,
      chunk_overlap: 50,
      index_method: 'high_quality',
      limit: 100,
    })
    expect(result.current.preview.chunks).toHaveLength(2)
    expect(result.current.preview.total).toBe(2)
    expect(result.current.preview.truncated).toBe(true)
    expect(result.current.preview.page).toBe(1)
    expect(result.current.preview.stale).toBe(false)

    act(() => {
      result.current.config.setChunkSize(2048)
    })
    expect(result.current.preview.stale).toBe(true)
  })

  it('预览失败时展示错误并清空结果与签名', async () => {
    mocks.previewChunks.mockRejectedValueOnce(new Error('boom'))
    const { result } = renderHook(
      () => {
        const config = useKnowledgeChunkConfig()
        const preview = useKnowledgeChunkPreview({ previewFile: PREVIEW_FILE, config })
        return preview
      },
      { wrapper },
    )
    await act(async () => {
      await result.current.handlePreview()
    })
    expect(result.current.error).toBe('boom')
    expect(result.current.chunks).toEqual([])
    expect(result.current.loading).toBe(false)
    expect(result.current.stale).toBe(false)
  })

  it('非 Error 失败回退到翻译文案', async () => {
    mocks.previewChunks.mockRejectedValueOnce('bad')
    const { result } = renderHook(
      () => {
        const config = useKnowledgeChunkConfig()
        const preview = useKnowledgeChunkPreview({ previewFile: PREVIEW_FILE, config })
        return preview
      },
      { wrapper },
    )
    await act(async () => {
      await result.current.handlePreview()
    })
    expect(result.current.error).toBe('预览失败')
  })
})
