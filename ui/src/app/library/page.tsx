import { LibraryShell } from '@/components/library/library-shell'

/**
 * 资料库页
 *
 * 单入口双标签: 知识库(复用现有页面) + 文件库。
 * 入口: 左侧边栏「资料库」(Alt+K)
 */
export default function LibraryPage() {
  return <LibraryShell />
}
