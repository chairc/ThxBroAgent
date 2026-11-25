import { MemoryManager } from '@/components/memory/memory-manager'

/**
 * 我的记忆页(轨道三M1/L2)
 *
 * 入口: 左侧边栏「更多」菜单(我的记忆)。Agent会话启动时冻结快照自动注入,
 * 本页提供人工查看/新增/删除。
 */
export default function MemoryPage() {
  return <MemoryManager />
}
