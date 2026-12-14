import { Suspense } from 'react'
import { OrganizationConsole } from '@/components/organization/organization-console'

/**
 * 组织控制台页
 *
 * 独立于 `/admin` 的路由；入口由组织管理员在开关开启时从系统管理跳转。
 * 使用 `useSearchParams` 读取 `?view=`，需要 Suspense 边界。
 */
export default function OrganizationPage() {
  return (
    <Suspense>
      <OrganizationConsole />
    </Suspense>
  )
}
