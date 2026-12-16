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

import { KnowledgeManager } from '@/components/knowledge/knowledge-manager'

/**
 * 知识库管理页
 *
 * 左右布局: 左侧知识库列表(创建/编辑/删除/启停), 右侧文档管理(导入/删除/检索预览)
 * 入口: 左侧边栏「知识库」导航项(Alt+K)
 */
export default function KnowledgePage() {
  return <KnowledgeManager />
}
