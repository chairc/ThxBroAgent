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

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { projectApi } from '@/lib/api'
import type { Project } from '@/lib/api'
import { useSessions } from '@/providers/sessions-provider'

type ProjectsContextValue = {
  /** 当前用户的项目列表 */
  projects: Project[]
  /** 列表加载中 */
  loading: boolean
  /** 当前选中的项目id(null=未选中, 任务区展示全部会话) */
  activeProjectId: string | null
  /** 选中/取消选中项目(传null取消) */
  setActiveProjectId: (projectId: string | null) => void
  /** 重新拉取项目列表 */
  refresh: () => Promise<void>
  /** 创建项目(成功返回新项目, 失败返回null) */
  createProject: (name: string) => Promise<Project | null>
  /** 重命名项目 */
  renameProject: (projectId: string, name: string) => Promise<boolean>
  /** 删除项目(仅解绑会话归属, 不删除会话) */
  deleteProject: (projectId: string) => Promise<boolean>
  /** 调整会话归属: projectId为null表示移出项目 */
  moveSession: (sessionId: string, projectId: string | null) => Promise<boolean>
}

const ProjectsContext = createContext<ProjectsContextValue | null>(null)

/**
 * 项目数据 Provider
 *
 * 提供项目列表与「当前选中项目」状态, 供左侧面板(项目区/任务区)共享,
 * 避免多个组件各自请求导致的数据不一致与重复刷新。
 *
 * 需嵌套在 SessionsProvider 内: 会话归属变更后需刷新会话列表(project_id变化)。
 */
export function ProjectsProvider({ children }: { children: React.ReactNode }) {
  const { refresh: refreshSessions } = useSessions()
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null)
  const initialFetchedRef = useRef(false)

  const refresh = useCallback(async () => {
    try {
      setLoading(true)
      const data = await projectApi.listProjects()
      setProjects(data?.projects ?? [])
    } catch (err) {
      console.error('[Projects] failed to fetch project list:', err)
    } finally {
      setLoading(false)
    }
  }, [])

  // 初始加载(仅一次)
  useEffect(() => {
    if (initialFetchedRef.current) return
    initialFetchedRef.current = true
    void refresh()
  }, [refresh])

  const createProject = useCallback(async (name: string): Promise<Project | null> => {
    try {
      const data = await projectApi.createProject({ name })
      const created: Project = {
        project_id: data.project_id,
        name,
        description: '',
      }
      setProjects((prev) => [created, ...prev])
      return created
    } catch (err) {
      console.error('[Projects] failed to create project:', err)
      return null
    }
  }, [])

  const renameProject = useCallback(async (projectId: string, name: string): Promise<boolean> => {
    try {
      await projectApi.renameProject(projectId, name)
      setProjects((prev) =>
        prev.map((p) => (p.project_id === projectId ? { ...p, name } : p))
      )
      return true
    } catch (err) {
      console.error('[Projects] failed to rename project:', err)
      return false
    }
  }, [])

  const deleteProject = useCallback(async (projectId: string): Promise<boolean> => {
    try {
      await projectApi.deleteProject(projectId)
      setProjects((prev) => prev.filter((p) => p.project_id !== projectId))
      // 删除的项目若正被选中, 回退到未选中(展示全部任务)
      setActiveProjectId((current) => (current === projectId ? null : current))
      // 会话归属已解绑, 刷新任务列表
      void refreshSessions()
      return true
    } catch (err) {
      console.error('[Projects] failed to delete project:', err)
      return false
    }
  }, [refreshSessions])

  const moveSession = useCallback(
    async (sessionId: string, projectId: string | null): Promise<boolean> => {
      try {
        await projectApi.assignSession({ session_id: sessionId, project_id: projectId })
        // 会话project_id变化需重新拉取会话列表(含SSE签名比对), 保证分组正确
        void refreshSessions()
        return true
      } catch (err) {
        console.error('[Projects] failed to reassign session ownership:', err)
        return false
      }
    },
    [refreshSessions]
  )

  return (
    <ProjectsContext.Provider
      value={{
        projects,
        loading,
        activeProjectId,
        setActiveProjectId,
        refresh,
        createProject,
        renameProject,
        deleteProject,
        moveSession,
      }}
    >
      {children}
    </ProjectsContext.Provider>
  )
}

export function useProjects(): ProjectsContextValue {
  const ctx = useContext(ProjectsContext)
  if (!ctx) {
    throw new Error('useProjects 必须在 ProjectsProvider 内使用')
  }
  return ctx
}
