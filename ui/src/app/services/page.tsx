import { MyServices } from '@/components/services/my-services'

/**
 * 我的服务页(普通用户自助接入MCP/A2A)
 *
 * 入口: 左侧边栏「更多」菜单 → 我的服务
 * 仅管理当前用户自建的服务,管理员全局配置仍在 /admin
 */
export default function ServicesPage() {
  return <MyServices />
}
