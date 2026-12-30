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

/**
 * 会话详情预览面板与弹层装配
 *
 * 装配文件预览(移动端全屏弹窗/桌面端可拖拽侧栏)、工具预览面板、
 * noVNC 全屏远程桌面覆盖层与技能提炼弹窗。
 */
import type { AttachmentFile } from '@/lib/session/session-events'
import type { ToolEvent } from '@/lib/api/types'
import { ExtractSkillDialog } from '@/components/chat/extract-skill-dialog'
import { FilePreviewPanel } from '@/components/preview/file-preview-panel'
import { ResizablePanel } from '@/components/preview/resizable-panel'
import { ToolPreviewPanel } from '@/components/preview/tool-preview-panel'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { VNCOverlay } from '@/components/vnc/vnc-overlay'

export type SessionPreviewPanelsProps = Readonly<{
  isMobile: boolean
  previewFile: AttachmentFile | null
  resolvedPreviewTool: ToolEvent | null
  previewSource: 'auto' | 'user'
  isSessionActive: boolean
  hasSandbox: boolean
  vncOpen: boolean
  sessionId: string
  onClosePreview: () => void
  onJumpToLatest: () => void
  onOpenVNC: () => void
}>

/**
 * 渲染文件预览与工具预览面板
 *
 * Args:
 *   props: 预览内容、设备形态、会话活跃状态与操作回调
 *
 * Returns:
 *   预览面板 JSX
 */
export function SessionPreviewPanels({
  isMobile,
  previewFile,
  resolvedPreviewTool,
  previewSource,
  isSessionActive,
  hasSandbox,
  vncOpen,
  sessionId,
  onClosePreview,
  onJumpToLatest,
  onOpenVNC,
}: SessionPreviewPanelsProps) {
  return (
    <>
      {/* 文件预览: 移动端全屏弹窗(可随时关闭回对话), 桌面端保留可拖拽侧栏 */}
      {previewFile && (isMobile ? (
        <Dialog open onOpenChange={(open) => { if (!open) onClosePreview() }}>
          <DialogContent
            showCloseButton={false}
            aria-describedby={undefined}
            className="inset-0 top-0 left-0 w-full h-full max-w-none translate-x-0 translate-y-0 rounded-none border-0 p-0 gap-0 flex flex-col overflow-hidden"
          >
            <DialogTitle className="sr-only">{previewFile.filename}</DialogTitle>
            <FilePreviewPanel file={previewFile} onClose={onClosePreview} />
          </DialogContent>
        </Dialog>
      ) : (
        <ResizablePanel className="animate-in slide-in-from-right duration-300" storageKey="file-preview-panel-width">
          <FilePreviewPanel file={previewFile} onClose={onClosePreview} />
        </ResizablePanel>
      ))}

      {/* 工具预览面板(可拖拽伸缩) */}
      {resolvedPreviewTool && (
        <ResizablePanel className="py-2 pr-2 animate-in slide-in-from-right duration-300" storageKey="tool-preview-panel-width">
          <ToolPreviewPanel
            tool={resolvedPreviewTool}
            onClose={onClosePreview}
            // 「跳转实时」只在回看历史工具(user模式)时才有意义:
            // auto模式下面板本来就跟随最新工具(浏览器工具即实时VNC),
            // 再展示该按钮会变成点了没反应的死按钮
            onJumpToLatest={previewSource === 'user' ? onJumpToLatest : undefined}
            onOpenVNC={(isSessionActive || hasSandbox) ? onOpenVNC : undefined}
            sessionId={sessionId}
            isLive={isSessionActive && !vncOpen}
            previewSource={previewSource}
          />
        </ResizablePanel>
      )}
    </>
  )
}

export type SessionDetailOverlaysProps = Readonly<{
  sessionId: string
  vncOpen: boolean
  onCloseVNC: () => void
  canUseSkills: boolean
  extractMessageId: string | null
  onCloseExtractSkill: () => void
}>

/**
 * 渲染 noVNC 覆盖层与技能提炼弹窗
 *
 * Args:
 *   props: 会话ID、VNC 开关、技能权限与技能提炼弹窗状态
 *
 * Returns:
 *   全屏覆盖层与弹窗 JSX
 */
export function SessionDetailOverlays({
  sessionId,
  vncOpen,
  onCloseVNC,
  canUseSkills,
  extractMessageId,
  onCloseExtractSkill,
}: SessionDetailOverlaysProps) {
  return (
    <>
      {/* noVNC 全屏远程桌面覆盖层 */}
      {vncOpen && (
        <VNCOverlay sessionId={sessionId} onClose={onCloseVNC} />
      )}

      {/* 从优秀回答提炼技能(草稿可编辑, 确认后才保存) */}
      <ExtractSkillDialog
        open={canUseSkills && extractMessageId !== null}
        onOpenChange={(open) => { if (!open) onCloseExtractSkill() }}
        sessionId={sessionId}
        messageId={extractMessageId || ''}
      />
    </>
  )
}
