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
 * 角色管理 - 角色详情编辑面板
 *
 * 承载已选角色的名称/描述编辑、只读提示、权限矩阵与保存入口的展示与回调转发；
 * 角色列表、弹窗、状态与请求仍由 UserRolePanel 持有，
 * 本模块同时导出角色编辑态派生与权限分类文案渲染的纯函数。
 */
import type { CSSProperties, RefObject } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminPermissionListData, AdminRole } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { permissionCategoryKey } from './permission-category'
import { permissionText } from './permission-label'
import type { RolePermissionScope } from './role-permission-scope'

/** 角色编辑态：作用域与只读判定 */
export type RoleEditState = {
  /** 角色作用域（平台 / 组织） */
  roleScope: RolePermissionScope
  /** 超级管理员平台角色：恒为全部权限 */
  isSuperAdminRole: boolean
  /** 组织内置角色：名称只读、权限可配置 */
  isBuiltinOrgRole: boolean
  /** 名称输入是否只读 */
  nameReadOnly: boolean
  /** 权限码是否只读 */
  codesReadOnly: boolean
}

/**
 * 派生角色编辑态（作用域、内置/超管身份与名称/权限只读判定）
 *
 * Args:
 *   role: 当前选中角色，可为空
 *   canWrite: 当前角色是否可写
 *   canReadCatalog: 当前是否可读取权限目录
 *
 * Returns:
 *   角色作用域与只读布尔标志
 */
export function resolveRoleEditState(
  role: AdminRole | null,
  canWrite: boolean,
  canReadCatalog: boolean,
): RoleEditState {
  const isSuperAdminRole = role?.scope === 'platform' && role.key === 'super_admin'
  const isBuiltinOrgRole = role?.scope === 'organization' && role.is_system
  const systemNameLocked = Boolean(
    role?.is_system
    && (role.scope !== 'platform' || role.key === 'super_admin'),
  )
  return {
    roleScope: role?.scope === 'organization' ? 'organization' : 'platform',
    isSuperAdminRole,
    isBuiltinOrgRole,
    nameReadOnly: !canWrite || systemNameLocked,
    codesReadOnly: !canWrite || !canReadCatalog || isSuperAdminRole,
  }
}

/**
 * 解析角色详情只读提示文案键
 *
 * Args:
 *   state: 角色编辑态
 *   canWrite: 当前角色是否可写
 *
 * Returns:
 *   只读提示的文案键；无需提示时返回 null
 */
export function resolveRoleEditorHintKey(
  state: Pick<RoleEditState, 'isSuperAdminRole' | 'isBuiltinOrgRole'>,
  canWrite: boolean,
): MessageKey | null {
  if (!canWrite) return 'admin.identity.roles.readonlyHint'
  if (state.isSuperAdminRole) return 'admin.identity.roles.superAdminAllPermissions'
  if (state.isBuiltinOrgRole) return 'admin.identity.roles.systemNameReadonlyHint'
  return null
}

/**
 * 渲染权限分类文案
 *
 * Args:
 *   translate: i18n 翻译函数
 *   category: 权限分类标识
 *
 * Returns:
 *   本地化分类文案；未登记分类回退原始标识
 */
export function renderCategoryLabel(
  translate: (key: MessageKey) => string,
  category: string,
): string {
  const key = permissionCategoryKey(category)
  return key ? translate(key) : category
}

/** 角色详情编辑面板属性 */
type RoleEditorPanelProps = {
  /** 右侧详情容器引用（切换角色时播放入场过渡） */
  contentRef: RefObject<HTMLDivElement | null>
  /** 当前选中角色，可为空 */
  selectedRole: AdminRole | null
  /** 角色编辑态派生结果 */
  editState: RoleEditState
  /** 当前角色是否可写 */
  canWrite: boolean
  /** 当前是否可读取权限目录 */
  canReadCatalog: boolean
  /** 名称草稿 */
  draftName: string
  /** 描述草稿 */
  draftDescription: string
  /** 当前作用域下展示的权限分类 */
  categories: AdminPermissionListData['categories']
  /** 当前勾选的权限码 */
  checkedCodes: string[]
  /** 保存中标记 */
  saving: boolean
  /** 名称草稿变更回调 */
  onNameChange: (value: string) => void
  /** 描述草稿变更回调 */
  onDescriptionChange: (value: string) => void
  /** 权限码勾选切换回调 */
  onToggleCode: (code: string) => void
  /** 保存回调 */
  onSave: () => void
}

/** 角色详情编辑面板：名称/描述、只读提示、权限矩阵与保存入口 */
export function RoleEditorPanel({
  contentRef,
  selectedRole,
  editState,
  canWrite,
  canReadCatalog,
  draftName,
  draftDescription,
  categories,
  checkedCodes,
  saving,
  onNameChange,
  onDescriptionChange,
  onToggleCode,
  onSave,
}: RoleEditorPanelProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { nameReadOnly, codesReadOnly } = editState
  const hintKey = resolveRoleEditorHintKey(editState, canWrite)
  return (
    <div ref={contentRef} className="min-w-0 flex-1 overflow-y-auto rounded-lg border p-4">
      {!selectedRole ? (
        <p className="text-sm text-muted-foreground">{t('admin.identity.roles.empty')}</p>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="role-name">{t('admin.identity.roles.name')}</Label>
              <Input
                id="role-name"
                value={draftName}
                disabled={nameReadOnly}
                onChange={(event) => onNameChange(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="role-desc">{t('admin.identity.roles.descriptionField')}</Label>
              <Input
                id="role-desc"
                value={draftDescription}
                disabled={nameReadOnly}
                onChange={(event) => onDescriptionChange(event.target.value)}
              />
            </div>
          </div>

          {hintKey ? (
            <p className="text-xs text-muted-foreground">{t(hintKey)}</p>
          ) : null}

          <div className="space-y-2">
            <p className="text-sm font-medium">{t('admin.identity.roles.permissions')}</p>
            {!canReadCatalog ? (
              <p className="text-xs text-muted-foreground">
                {t('admin.identity.roles.catalogNoPermission')}
              </p>
            ) : Object.entries(categories).map(([category, items]) => (
              <div key={category} className="rounded-md border p-3">
                <p className="mb-2 text-xs font-medium text-muted-foreground">
                  {renderCategoryLabel(t, category)}
                </p>
                <div className={cn('grid gap-1.5 sm:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                  {items.map((permission, index) => (
                    <label
                      key={permission.code}
                      className={cn(
                        'flex items-start gap-2 text-xs',
                        codesReadOnly ? 'cursor-not-allowed opacity-80' : 'cursor-pointer',
                        motionEnabled && 'motion-list-item',
                      )}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <input
                        type="checkbox"
                        className="mt-0.5 accent-primary"
                        checked={checkedCodes.includes(permission.code)}
                        disabled={codesReadOnly}
                        onChange={() => onToggleCode(permission.code)}
                      />
                      <span className="min-w-0">
                        <span className="block truncate font-mono">{permission.code}</span>
                        <span className="block truncate text-muted-foreground">
                          {permissionText(t, permission).name}
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>

          {canWrite && canReadCatalog && (
            <div className="flex justify-end">
              <Button size="sm" onClick={onSave} disabled={saving || (!nameReadOnly && !draftName.trim())}>
                {saving ? t('admin.identity.saving') : t('admin.identity.save')}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
