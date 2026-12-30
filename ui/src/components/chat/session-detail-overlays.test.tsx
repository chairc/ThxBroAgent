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

import type { ComponentProps, ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import type { ToolEvent } from '@/lib/api/types'
import type { AttachmentFile } from '@/lib/session/session-events'
import { SessionDetailOverlays, SessionPreviewPanels } from './session-detail-overlays'

vi.mock('@/components/preview/file-preview-panel', () => ({
  FilePreviewPanel: ({ file, onClose }: { file: AttachmentFile; onClose: () => void }) => (
    <div data-testid="file-preview-panel" data-filename={file.filename}>
      <button onClick={onClose}>close-file</button>
    </div>
  ),
}))

vi.mock('@/components/preview/resizable-panel', () => ({
  ResizablePanel: ({
    className,
    storageKey,
    children,
  }: {
    className: string
    storageKey: string
    children: ReactNode
  }) => (
    <div data-testid="resizable-panel" data-class-name={className} data-storage-key={storageKey}>
      {children}
    </div>
  ),
}))

vi.mock('@/components/preview/tool-preview-panel', () => ({
  ToolPreviewPanel: ({
    tool,
    onClose,
    onJumpToLatest,
    onOpenVNC,
    sessionId,
    isLive,
    previewSource,
  }: {
    tool: ToolEvent
    onClose: () => void
    onJumpToLatest?: () => void
    onOpenVNC?: () => void
    sessionId: string
    isLive: boolean
    previewSource: string
  }) => (
    <div
      data-testid="tool-preview-panel"
      data-tool={tool.name}
      data-has-jump={String(Boolean(onJumpToLatest))}
      data-has-vnc={String(Boolean(onOpenVNC))}
      data-session-id={sessionId}
      data-live={String(isLive)}
      data-preview-source={previewSource}
    >
      <button onClick={onClose}>close-tool</button>
      <button onClick={() => onJumpToLatest?.()}>jump-latest</button>
      <button onClick={() => onOpenVNC?.()}>open-vnc</button>
    </div>
  ),
}))

vi.mock('@/components/ui/dialog', () => ({
  Dialog: ({ children }: { children: ReactNode }) => <div data-testid="dialog">{children}</div>,
  DialogContent: ({ children, className }: { children: ReactNode; className?: string }) => (
    <div data-testid="dialog-content" data-class-name={className}>
      {children}
    </div>
  ),
  DialogTitle: ({ children }: { children: ReactNode }) => <div data-testid="dialog-title">{children}</div>,
}))

vi.mock('@/components/vnc/vnc-overlay', () => ({
  VNCOverlay: ({ sessionId, onClose }: { sessionId: string; onClose: () => void }) => (
    <div data-testid="vnc-overlay" data-session-id={sessionId}>
      <button onClick={onClose}>close-vnc</button>
    </div>
  ),
}))

vi.mock('@/components/chat/extract-skill-dialog', () => ({
  ExtractSkillDialog: ({
    open,
    onOpenChange,
    sessionId,
    messageId,
  }: {
    open: boolean
    onOpenChange: (open: boolean) => void
    sessionId: string
    messageId: string
  }) => (
    <div
      data-testid="extract-skill-dialog"
      data-open={String(open)}
      data-session-id={sessionId}
      data-message-id={messageId}
    >
      <button onClick={() => onOpenChange(false)}>close-extract</button>
      <button onClick={() => onOpenChange(true)}>open-extract</button>
    </div>
  ),
}))

const file: AttachmentFile = {
  id: 'f1',
  filename: 'report.pdf',
  extension: 'pdf',
  size: 1024,
}

const tool: ToolEvent = {
  name: 'browser',
  function: 'screenshot',
  args: {},
}

function renderPreview(props: Partial<ComponentProps<typeof SessionPreviewPanels>> = {}) {
  return render(
    <SessionPreviewPanels
      isMobile={false}
      previewFile={null}
      resolvedPreviewTool={null}
      previewSource="auto"
      isSessionActive={false}
      hasSandbox={false}
      vncOpen={false}
      sessionId="s1"
      onClosePreview={vi.fn()}
      onJumpToLatest={vi.fn()}
      onOpenVNC={vi.fn()}
      {...props}
    />,
  )
}

describe('SessionPreviewPanels', () => {
  it('无预览内容时不渲染面板', () => {
    renderPreview()
    expect(screen.queryByTestId('resizable-panel')).toBeNull()
  })

  it('桌面端文件预览使用可拖拽侧栏并透传关闭回调', () => {
    const onClosePreview = vi.fn()
    renderPreview({ previewFile: file, onClosePreview })
    expect(screen.getByTestId('resizable-panel').getAttribute('data-storage-key'))
      .toBe('file-preview-panel-width')
    expect(screen.getByTestId('file-preview-panel').getAttribute('data-filename')).toBe('report.pdf')
    fireEvent.click(screen.getByText('close-file'))
    expect(onClosePreview).toHaveBeenCalledTimes(1)
  })

  it('移动端文件预览使用全屏弹窗并显示文件名标题', () => {
    renderPreview({ isMobile: true, previewFile: file })
    expect(screen.getByTestId('dialog')).toBeTruthy()
    expect(screen.getByTestId('dialog-title').textContent).toBe('report.pdf')
    expect(screen.queryByTestId('resizable-panel')).toBeNull()
  })

  it('auto 模式工具预览隐藏跳转实时按钮, 活跃时开放 VNC 入口', () => {
    renderPreview({ resolvedPreviewTool: tool, isSessionActive: true })
    const panel = screen.getByTestId('tool-preview-panel')
    expect(panel.getAttribute('data-has-jump')).toBe('false')
    expect(panel.getAttribute('data-has-vnc')).toBe('true')
    expect(panel.getAttribute('data-live')).toBe('true')
  })

  it('user 模式工具预览显示跳转实时按钮, 非活跃且无沙箱时隐藏 VNC 入口', () => {
    renderPreview({ resolvedPreviewTool: tool, previewSource: 'user' })
    const panel = screen.getByTestId('tool-preview-panel')
    expect(panel.getAttribute('data-has-jump')).toBe('true')
    expect(panel.getAttribute('data-has-vnc')).toBe('false')
    expect(panel.getAttribute('data-live')).toBe('false')
  })

  it('VNC 打开时工具预览标记为非实时', () => {
    renderPreview({ resolvedPreviewTool: tool, isSessionActive: true, vncOpen: true })
    expect(screen.getByTestId('tool-preview-panel').getAttribute('data-live')).toBe('false')
  })

  it('工具预览面板关闭按钮复用预览关闭回调', () => {
    const onClosePreview = vi.fn()
    renderPreview({ resolvedPreviewTool: tool, onClosePreview })
    fireEvent.click(screen.getByText('close-tool'))
    expect(onClosePreview).toHaveBeenCalledTimes(1)
  })
})

function renderOverlays(props: Partial<ComponentProps<typeof SessionDetailOverlays>> = {}) {
  return render(
    <SessionDetailOverlays
      sessionId="s1"
      vncOpen={false}
      onCloseVNC={vi.fn()}
      canUseSkills={false}
      extractMessageId={null}
      onCloseExtractSkill={vi.fn()}
      {...props}
    />,
  )
}

describe('SessionDetailOverlays', () => {
  it('VNC 关闭时不渲染覆盖层', () => {
    renderOverlays()
    expect(screen.queryByTestId('vnc-overlay')).toBeNull()
  })

  it('VNC 打开时渲染覆盖层并透传关闭回调', () => {
    const onCloseVNC = vi.fn()
    renderOverlays({ vncOpen: true, onCloseVNC })
    expect(screen.getByTestId('vnc-overlay').getAttribute('data-session-id')).toBe('s1')
    fireEvent.click(screen.getByText('close-vnc'))
    expect(onCloseVNC).toHaveBeenCalledTimes(1)
  })

  it('技能读写权限与提炼目标同时满足时才打开提炼弹窗', () => {
    const { unmount } = renderOverlays({ canUseSkills: false, extractMessageId: 'e1' })
    expect(screen.getByTestId('extract-skill-dialog').getAttribute('data-open')).toBe('false')
    unmount()

    renderOverlays({ canUseSkills: true, extractMessageId: 'e1' })
    const dialog = screen.getByTestId('extract-skill-dialog')
    expect(dialog.getAttribute('data-open')).toBe('true')
    expect(dialog.getAttribute('data-message-id')).toBe('e1')
  })

  it('提炼目标缺失时 messageId 回落空串且关闭弹窗仅响应关闭动作', () => {
    const onCloseExtractSkill = vi.fn()
    renderOverlays({ canUseSkills: true, extractMessageId: null, onCloseExtractSkill })
    const dialog = screen.getByTestId('extract-skill-dialog')
    expect(dialog.getAttribute('data-message-id')).toBe('')
    fireEvent.click(screen.getByText('open-extract'))
    expect(onCloseExtractSkill).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('close-extract'))
    expect(onCloseExtractSkill).toHaveBeenCalledTimes(1)
  })
})
