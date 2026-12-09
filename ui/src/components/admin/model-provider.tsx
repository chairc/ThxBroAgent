'use client'

/**
 * 系统管理 - 模型供应商入口
 *
 * 使用数据库模型目录界面（官方/个人/用量）；旧四页签 yaml 配置已随
 * 模型配置库化（U12）一并删除。
 */
import { ModelCatalogAdmin } from '@/components/admin/model-catalog-admin'

export function ModelProvider() {
  return <ModelCatalogAdmin />
}
