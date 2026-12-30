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

import {useState, useRef, forwardRef, useImperativeHandle, useEffect} from 'react'
import {cn, formatFileSize} from '@/lib/utils'
import {ScrollArea, ScrollBar} from '@/components/ui/scroll-area'
import {Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle} from '@/components/ui/item'
import {Avatar, AvatarGroupCount} from '@/components/ui/avatar'
import {ArrowUp, FileText, FolderUp, Paperclip, Plus, XCircle, Loader2, Pause} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {fileApi} from '@/lib/api/file'
import {collectFilesFromEntries, DEFAULT_MAX_FILES, type EntryLike} from '@/lib/files/file-collector'
import type {LocalScopePrefs} from '@/lib/local/local-scope'
import {clearChatDraft, readChatDraft, writeChatDraft} from '@/lib/chat/chat-draft'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useShortcutBindings} from '@/hooks/use-shortcut-bindings'
import {useAssetPermission} from '@/hooks/use-asset-permission'
import {comboFromKeyboardEvent} from '@/lib/ui/shortcut-bindings'
import type {ChatSendMode} from '@/lib/ui/chat-flow-prefs'
import {SEND_MESSAGE_ACTION} from '@/lib/ui/shortcuts'
import {useI18n} from '@/i18n/provider'
import type {FileInfo} from '@/lib/api/types'
import {toast} from 'sonner'
import {ChatInputLocalScopeControls, useChatLocalScope} from './chat-input-local-scope'
import {ChatInputKnowledgeDropdown, KnowledgePlusMenuItem, useChatKnowledge} from './chat-input-knowledge'
import {PlusSkillSubmenu, SelectedSkillChips, SkillSuggestMenu, useChatInputSkills} from './chat-input-skills'

/** 资料库"加入对话"待发送附件暂存键 */
const DRIVE_PENDING_ATTACHMENTS_KEY = 'drive_pending_attachments'

export type {LocalScopePrefs}

type ChatInputProps = Readonly<{
  className?: string
  /** 透传到根容器的内联样式(入场动效延迟等) */
  style?: React.CSSProperties
  onInputValueChange?: (value: string) => void
  onSend?: (message: string, files: FileInfo[], localPrefs?: LocalScopePrefs, skillIds?: string[]) => Promise<void>
  disabled?: boolean
  /** 当前会话 ID，上传附件时会关联到该会话 */
  sessionId?: string | null
  /** 任务是否正在运行中 */
  isRunning?: boolean
  /** 点击暂停按钮的回调 */
  onStop?: () => void
  /**
   * 当前挂载的知识库id(空=全部启用库)
   *
   * 会话详情页传服务端挂载值; 新建任务页传本地预选值。
   */
  kbIds?: string[]
  /**
   * 会话已生效/发起前预选的本机作用域
   *
   * 详情页用于回填工作空间与默认权限下拉(服务端持久化或首条消息预选值);
   * 新建任务页不传。
   */
  scopePrefs?: LocalScopePrefs
  /**
   * 知识库挂载变更回调(新建任务页使用)
   *
   * 未建会话时挂载结果无处保存, 由父级暂存并在建会话后应用;
   * 传入该回调即视为允许在选择器内挂载知识库。
   */
  onKbIdsChange?: (ids: string[]) => void
  /** 运行中回车提示: 队列关闭且存在派活入口时,拦截注定失败的回车并给出替代动作 */
  busyHintEnabled?: boolean
  /** 拦截回车后的提示回调(由会话页负责文案,输入区不硬编码) */
  onBusyHint?: () => void
  /**
   * 运行中发送方式(本机偏好): 排队 / 立即发送
   *
   * 缺省 `queue` = 改动前行为; `immediate` 时运行中仍可直接发送(由会话页负责打断编排)。
   */
  sendMode?: ChatSendMode
  /**
   * 发送按钮左侧的附加控件槽位
   *
   * 会话详情页在此注入模型选择器；不传时布局与原来一致。
   */
  modelPicker?: React.ReactNode
}>

export interface ChatInputRef {
  setInputText: (text: string) => void
  getInputValue: () => string
  getFiles: () => FileInfo[]
}

export const ChatInput = forwardRef<ChatInputRef, ChatInputProps>(
  ({ className, style, onInputValueChange, onSend, disabled = false, sessionId, isRunning = false, onStop, kbIds, scopePrefs, onKbIdsChange, busyHintEnabled = false, onBusyHint, sendMode = 'queue', modelPicker }, ref) => {
    const [files, setFiles] = useState<FileInfo[]>([])
    const [uploading, setUploading] = useState(false)
    const [sending, setSending] = useState(false)
    const [inputValue, setInputValue] = useState('')
    const [isDragging, setIsDragging] = useState(false)
    const fileInputRef = useRef<HTMLInputElement>(null)
    const folderInputRef = useRef<HTMLInputElement>(null)
    const textareaRef = useRef<HTMLTextAreaElement>(null)
    // P1-3: 开关关闭时不出现"运行中发送"入口, 按钮态与现状逐项一致
    const uiFeatures = useUiFeatures()
    const {t} = useI18n()
    // 任务对话内知识库/技能按资产权限三态门控:
    // 读码控制列表展示与加载, 写码控制挂载/选择等写操作
    const {canRead: canReadKnowledge, canWrite: canWriteKnowledge} = useAssetPermission(
      'asset.library.knowledge.read',
      'asset.library.knowledge.write',
    )
    const {canRead: canReadSkills, canWrite: canWriteSkills} = useAssetPermission(
      'asset.skill.read',
      'asset.skill.write',
    )
    // 发送快捷键绑定(与 设置 → 快捷键 同源)
    const shortcutBindings = useShortcutBindings()

    // 资料库"加入对话": 读取待发送附件并监听文件库事件, 发送后由既有附件链路处理
    useEffect(() => {
      const append = (file: FileInfo) => {
        setFiles((current) =>
          current.some((item) => item.id === file.id) ? current : [...current, file]
        )
      }
      try {
        const raw = sessionStorage.getItem(DRIVE_PENDING_ATTACHMENTS_KEY)
        if (raw) {
          const pending = JSON.parse(raw) as FileInfo[]
          if (Array.isArray(pending)) pending.forEach(append)
          sessionStorage.removeItem(DRIVE_PENDING_ATTACHMENTS_KEY)
        }
      } catch {
        sessionStorage.removeItem(DRIVE_PENDING_ATTACHMENTS_KEY)
      }
      const handler = (event: Event) => {
        const file = (event as CustomEvent<FileInfo>).detail
        if (file?.id) append(file)
      }
      window.addEventListener('drive:attach', handler)
      return () => window.removeEventListener('drive:attach', handler)
    }, [])

    // 会话级本机作用域: 状态、节点探测与文件夹选择收敛在独立模块
    const localScope = useChatLocalScope(sessionId, scopePrefs)

    // 会话知识库挂载: 状态、保存与面板收敛在独立模块
    const knowledge = useChatKnowledge({
      canRead: canReadKnowledge,
      canWrite: canWriteKnowledge,
      sessionId,
      kbIds,
      onKbIdsChange,
    })

    // / 技能候选与加号菜单技能列表: 状态、分页搜索与视图收敛在独立模块
    const skills = useChatInputSkills({
      canRead: canReadSkills,
      canWrite: canWriteSkills,
      inputValue,
      setInputValue,
      onInputValueChange,
      sessionId,
      sessionDraftEnabled: uiFeatures.session_draft,
      textareaRef,
    })

    const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      const value = e.target.value
      setInputValue(value)
      onInputValueChange?.(value)
      if (uiFeatures.session_draft) writeChatDraft(sessionId, value)
      adjustTextareaHeight()
      skills.updateSkillMenu(value, e.target.selectionStart ?? value.length)
    }

    /** 自适应高度: 内容驱动高度增长, 上限200px超出滚动 */
    const adjustTextareaHeight = () => {
      const el = textareaRef.current
      if (!el) return
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 200)}px`
    }

    // 值变化时重算高度(外部setInputText/清空等场景)
    useEffect(() => {
      adjustTextareaHeight()
    }, [inputValue])

    const lastDraftSessionRef = useRef<string | null | undefined>(undefined)
    /**
     * 草稿回填: 切换会话时用该会话草稿重置输入框;
     * 首次挂载仅在输入框为空时回填,避免覆盖用户已输入内容。
     */
    useEffect(() => {
      if (!uiFeatures.session_draft) return
      const switched =
        lastDraftSessionRef.current !== undefined && lastDraftSessionRef.current !== sessionId
      lastDraftSessionRef.current = sessionId
      const saved = readChatDraft(sessionId)
      if (switched) {
        setInputValue(saved ?? '')
        return
      }
      setInputValue((cur) => cur || (saved ?? ''))
    }, [sessionId, uiFeatures.session_draft])

    useImperativeHandle(ref, () => ({
      setInputText: (text: string) => {
        setInputValue(text)
        onInputValueChange?.(text)
        if (uiFeatures.session_draft) writeChatDraft(sessionId, text)
        // 聚焦到输入框
        textareaRef.current?.focus()
      },
      getInputValue: () => inputValue,
      getFiles: () => files,
    }))

    const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
      const selectedFiles = event.target.files
      if (!selectedFiles || selectedFiles.length === 0) {
        return
      }
      await uploadFiles(Array.from(selectedFiles))
      // 重置input，以便可以重复选择同一文件
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    }

    /** 文件夹选择(webkitdirectory浏览器自动递归展开为文件列表) */
    const handleFolderSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
      const selectedFiles = event.target.files
      if (!selectedFiles || selectedFiles.length === 0) {
        return
      }
      let list = Array.from(selectedFiles)
      if (list.length > DEFAULT_MAX_FILES) {
        toast.warning(t('chat.input.folderFileLimit', { total: list.length, max: DEFAULT_MAX_FILES }))
        list = list.slice(0, DEFAULT_MAX_FILES)
      }
      await uploadFiles(list)
      if (folderInputRef.current) {
        folderInputRef.current.value = ''
      }
    }

    /** 核心上传逻辑: 接收 File 数组, 上传并更新文件列表(供选择和拖拽复用) */
    const uploadFiles = async (selectedFiles: File[]) => {
      if (selectedFiles.length === 0) return

      setUploading(true)

      try {
        const uploadPromises = selectedFiles.map(async (file) => {
          try {
            const fileInfo = await fileApi.uploadFile({
              file,
              ...(sessionId && { session_id: sessionId }),
            })
            return fileInfo
          } catch (error) {
            const errorMessage = error instanceof Error ? error.message : t('chat.input.uploadFailed')
            toast.error(t('chat.input.fileUploadFailed', { name: file.name, reason: errorMessage }))
            return null
          }
        })

        const uploadedFiles = (await Promise.all(uploadPromises)).filter(
          (file): file is FileInfo => file !== null
        )

        if (uploadedFiles.length > 0) {
          setFiles((prev) => [...prev, ...uploadedFiles])
          toast.success(t('chat.input.uploadSuccess', { count: uploadedFiles.length }))
        }
      } catch {
        toast.error(t('chat.input.uploadError'))
      } finally {
        setUploading(false)
      }
    }

    /** 拖拽上传: dragover 阻止默认行为并标记拖拽态 */
    const handleDragOver = (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      if (!isDragging) setIsDragging(true)
    }

    /** 拖拽上传: dragleave 取消拖拽态 */
    const handleDragLeave = (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)
    }

    /** 拖拽上传: drop 处理文件/文件夹释放
     *  目录经webkitGetAsEntry递归展开(跳过node_modules等常见垃圾目录);
     *  无entry API的旧环境回退散文件语义 */
    const handleDrop = async (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)
      if (uploading) return
      const items = Array.from(e.dataTransfer.items ?? [])
      const entries = items
        .map((item) => (typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null))
        .filter((entry): entry is FileSystemEntry => entry !== null)
      if (entries.length > 0) {
        const { files: collected, truncated, skippedDirs } =
          await collectFilesFromEntries(entries as unknown as EntryLike[])
        if (collected.length === 0) {
          toast.error(t('chat.input.noUploadableFiles'))
          return
        }
        if (truncated) {
          toast.warning(t('chat.input.fileLimitExceeded', { max: DEFAULT_MAX_FILES }))
        }
        if (skippedDirs.length > 0) {
          toast.info(t('chat.input.skippedDirs', { dirs: skippedDirs.join(', ') }))
        }
        await uploadFiles(collected)
        return
      }
      const droppedFiles = e.dataTransfer.files
      if (droppedFiles?.length) {
        await uploadFiles(Array.from(droppedFiles))
      }
    }

    const handleUploadClick = () => {
      fileInputRef.current?.click()
    }

    const handleRemoveFile = (fileId: string) => {
      setFiles((prev) => prev.filter((file) => file.id !== fileId))
    }

    const handleSend = async () => {
      const trimmedMessage = inputValue.trim()

      // 验证消息不为空
      if (!trimmedMessage) {
        toast.error(t('chat.input.emptyMessage'))
        textareaRef.current?.focus()
        return
      }

      // 如果提供了 onSend 回调，使用它
      if (onSend) {
        setSending(true)
        try {
          // W2/Z: 会话级作用域仅客户端随消息提交(浏览器上下文不携带,
          // 默认值不携带=节点面板默认行为)
          const localPrefs = localScope.buildLocalPrefs()
          const skillIds = skills.canSelectSkills ? skills.selectedSkills.map((s) => s.skill_id) : []
          await onSend(trimmedMessage, files, localPrefs, skillIds.length ? skillIds : undefined)
          // 发送成功后清空输入框和文件列表
          setInputValue('')
          setFiles([])
          skills.resetAfterSend()
          onInputValueChange?.('')
          if (uiFeatures.session_draft) clearChatDraft(sessionId)
        } catch (error) {
          // 错误处理由 onSend 内部处理
          console.error('Failed to send message:', error)
        } finally {
          setSending(false)
        }
      }
    }

    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      // 中文输入法组合输入期间不触发技能选择/发送(Enter用于确认候选词)
      if (skills.composingRef.current || (e.nativeEvent as KeyboardEvent).isComposing) {
        return
      }
      // / 技能菜单: 上下选择/Enter确认/Esc关闭, 优先于发送
      if (skills.skillMenu.open && skills.canSelectSkills && skills.filteredSkillOptions.length > 0) {
        if (e.key === 'ArrowDown') {
          e.preventDefault()
          skills.setSkillMenu((prev) => ({ ...prev, index: (prev.index + 1) % skills.filteredSkillOptions.length }))
          return
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault()
          skills.setSkillMenu((prev) => ({
            ...prev,
            index: (prev.index - 1 + skills.filteredSkillOptions.length) % skills.filteredSkillOptions.length,
          }))
          return
        }
        if (e.key === 'Enter' || e.key === 'Tab') {
          e.preventDefault()
          skills.selectSkill(skills.filteredSkillOptions[Math.min(skills.skillMenu.index, skills.filteredSkillOptions.length - 1)])
          return
        }
      }
      if (e.key === 'Escape' && skills.skillMenu.open) {
        e.preventDefault()
        skills.closeSkillMenu()
        return
      }
      // 发送快捷键: 默认 Enter, 可在 设置 → 快捷键 修改; 未绑定时回车只换行
      const sendCombo = shortcutBindings[SEND_MESSAGE_ACTION]
      if (sendCombo && comboFromKeyboardEvent(e.nativeEvent as KeyboardEvent) === sendCombo) {
        e.preventDefault()
        // 运行中且未开队列(且非「立即发送」): 直接发送必然被 SESSION_BUSY 拒绝。
        // 仅在存在替代动作(派活入口)时拦下并指路,否则保持原行为。
        if (isRunning && sendMode !== 'immediate' && !uiFeatures.queued_execution && busyHintEnabled) {
          onBusyHint?.()
          return
        }
        handleSend()
      }
    }

    return (
    <div
      className={cn(
        'flex flex-col bg-card w-full rounded-2xl py-3 border transition-colors',
        isDragging && 'border-border ring-2 ring-ring/50',
        className,
      )}
      style={style}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {/* 顶部的文件列表 */}
      {files.length > 0 && (
        <div className="w-full px-4 mb-1">
          <ScrollArea className="w-full whitespace-nowrap">
            <div className="flex w-max space-x-4 pb-4">
              {files.map((file) => (
                <Item
                  key={file.id}
                  variant="muted"
                  className="p-2 flex-shrink-0 gap-2"
                >
                  {/* 左侧文件图标 */}
                  <ItemMedia>
                    <Avatar className="size-8">
                      <AvatarGroupCount>
                        <FileText/>
                      </AvatarGroupCount>
                    </Avatar>
                  </ItemMedia>
                  {/* 文件信息 */}
                  <ItemContent className="gap-0">
                    <ItemTitle className="text-sm text-foreground">{file.filename}</ItemTitle>
                    <ItemDescription className="text-xs">
                      {file.extension} · {formatFileSize(file.size)}
                    </ItemDescription>
                  </ItemContent>
                  <ItemActions>
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      className="cursor-pointer"
                      onClick={() => handleRemoveFile(file.id)}
                      disabled={uploading}
                    >
                      <XCircle/>
                    </Button>
                  </ItemActions>
                </Item>
              ))}
            </div>
            <ScrollBar orientation="horizontal"/>
          </ScrollArea>
        </div>
      )}
      {/* 已选技能引用 */}
      <SelectedSkillChips
        selectedSkills={skills.selectedSkills}
        canWrite={canWriteSkills}
        onRemove={skills.removeSelectedSkill}
      />
      {/* 中间输入框 */}
      <div className="relative px-4 mb-3">
        <textarea
          ref={textareaRef}
          rows={1}
          value={inputValue}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onCompositionStart={() => { skills.composingRef.current = true }}
          onCompositionEnd={(e) => {
            skills.composingRef.current = false
            skills.updateSkillMenu(e.currentTarget.value, e.currentTarget.selectionStart ?? e.currentTarget.value.length)
          }}
          onBlur={() => skills.closeSkillMenu()}
          placeholder={skills.placeholder}
          className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
          style={{maxHeight: '200px'}}
          disabled={sending || disabled}
        />
        <SkillSuggestMenu
          menu={skills.skillMenu}
          enabled={skills.canSelectSkills}
          loading={skills.skillLoading}
          options={skills.filteredSkillOptions}
          onSelect={skills.selectSkill}
        />
      </div>
      {/* 底部上传&发送按钮 */}
      {/* 窄屏时允许换行, 避免左侧控件过宽把按钮挤出输入框 */}
      <footer className="flex w-full flex-wrap items-center gap-2 px-3">
        {/* 上传按钮 */}
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFileSelect}
            disabled={uploading}
          />
          {/* webkitdirectory为浏览器非标准属性(Chrome/Edge/Electron支持), spread透传绕过TS声明缺失 */}
          <input
            ref={folderInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFolderSelect}
            disabled={uploading}
            {...({ webkitdirectory: '', directory: '' } as React.InputHTMLAttributes<HTMLInputElement>)}
          />
          {/* 加号: 文件/文件夹/技能入口(技能二级列表桌面悬停、移动端点按) */}
          <div
            ref={skills.plusMenuRef}
            className="relative"
            onMouseLeave={skills.closeSkillSubSoon}
          >
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={skills.togglePlusMenu}
              disabled={uploading || disabled}
              title={t('chat.input.moreActions')}
              aria-haspopup="menu"
              aria-expanded={skills.plusMenuOpen}
            >
              <Plus className={cn('size-4 transition-transform duration-200', skills.plusMenuOpen && 'rotate-45')} />
            </Button>
            {skills.plusMenuOpen && (
              <div
                role="menu"
                aria-label={t('chat.input.moreActions')}
                className="absolute bottom-full left-0 z-30 mb-2 w-48 rounded-lg border bg-popover p-1 shadow-md"
              >
                <button
                  type="button"
                  role="menuitem"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                  onClick={() => {
                    skills.closePlusMenu()
                    handleUploadClick()
                  }}
                >
                  <Paperclip className="size-4 text-muted-foreground" />
                  {t('chat.input.uploadFile')}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                  onClick={() => {
                    skills.closePlusMenu()
                    folderInputRef.current?.click()
                  }}
                >
                  <FolderUp className="size-4 text-muted-foreground" />
                  {t('chat.input.uploadFolder')}
                </button>
                <PlusSkillSubmenu
                  controller={skills}
                  canRead={canReadSkills}
                  canWrite={canWriteSkills}
                />
                {/* 知识库入口: 与底部按钮共用选择面板, 此处仅负责打开 */}
                <KnowledgePlusMenuItem
                  controller={knowledge}
                  onSelect={() => {
                    skills.closePlusMenu()
                    knowledge.setMenuOpen(true)
                  }}
                />
              </div>
            )}
          </div>
          <Button
            variant="outline"
            className="rounded-full w-8 h-8 cursor-pointer"
            onClick={handleUploadClick}
            disabled={uploading}
            title={t('chat.input.selectFile')}
          >
            {uploading ? (
              <Loader2 className="size-4 animate-spin"/>
            ) : (
              <Paperclip/>
            )}
          </Button>
          <Button
            variant="outline"
            className="rounded-full w-8 h-8 cursor-pointer"
            onClick={() => folderInputRef.current?.click()}
            disabled={uploading}
            title={t('chat.input.selectFolder')}
          >
            <FolderUp/>
          </Button>
          {/* 会话知识库挂载: 仅会话详情页展示, 勾选后立即保存到会话白名单
              未挂载时只显示图标, 已挂载时显示数量; 面板同时供加号菜单入口打开 */}
          <ChatInputKnowledgeDropdown controller={knowledge} uploading={uploading} />
          {/* W2/AB会话级本地节点作用域(WorkBuddy式): 仅桌面客户端展示;
              新建任务页可折叠为「高级」, 详情页直接展示并允许中途调整 */}
          <ChatInputLocalScopeControls
            controller={localScope}
            uploading={uploading}
            sessionId={sessionId}
            quickStart={uiFeatures.quick_start}
          />
        </div>
        {/* 发送/暂停按钮 */}
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {/* 发送按钮左侧附加控件(会话页注入模型选择器) */}
          {modelPicker && <div className="flex items-center">{modelPicker}</div>}
          {isRunning && (uiFeatures.queued_execution || sendMode === 'immediate') && (
            // 运行中允许继续发送: 排队模式进会话队列(严格 FIFO),
            // 立即发送模式由会话页先停止当前轮再发送本条
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={handleSend}
              disabled={sending || disabled || !inputValue.trim()}
              title={
                sendMode === 'immediate'
                  ? t('chat.input.sendImmediateTitle')
                  : t('chat.input.sendAndQueueTitle')
              }
            >
              {sending ? <Loader2 className="size-4 animate-spin"/> : <ArrowUp/>}
            </Button>
          )}
          {isRunning ? (
            // 任务运行中时显示暂停按钮
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={onStop}
              disabled={!onStop}
            >
              <Pause className="size-4" />
            </Button>
          ) : (
            // 任务未运行时显示发送按钮
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={handleSend}
              disabled={sending || disabled || !inputValue.trim()}
            >
              {sending ? (
                <Loader2 className="size-4 animate-spin"/>
              ) : (
                <ArrowUp/>
              )}
            </Button>
          )}
        </div>
      </footer>
    </div>
    )
  }
)

ChatInput.displayName = 'ChatInput'