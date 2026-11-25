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
