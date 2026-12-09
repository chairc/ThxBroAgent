'use client'

/**
 * 系统管理 - 模型供应商视图入口
 *
 * `model_catalog` 开启时使用数据库模型目录新界面（官方/个人/用量）；
 * 关闭时保持改造前的四页签 yaml 配置界面，渲染与请求均与现状一致。
 */
import { useUiFeatures } from '@/hooks/use-ui-features'
import { ModelCatalogAdmin } from '@/components/admin/model-catalog-admin'
import { ModelProviderLegacy } from '@/components/admin/model-provider-legacy'

export function ModelProvider() {
  const features = useUiFeatures()
  return features.model_catalog ? <ModelCatalogAdmin /> : <ModelProviderLegacy />
}
