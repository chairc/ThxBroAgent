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

import { TaskManagementPanel } from '@/components/automation/task-management-panel'

/**
 * 自动化任务管理页
 *
 * 三视图: 已配置(定时任务) / 执行历史 / 任务模板
 * 入口: 左侧边栏「自动化」导航项
 */
export default function AutomationPage() {
  return <TaskManagementPanel />
}
