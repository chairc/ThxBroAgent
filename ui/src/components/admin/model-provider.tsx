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
