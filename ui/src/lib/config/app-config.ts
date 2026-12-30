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

/**
 * 应用品牌名称统一配置(前端单一事实源)
 *
 * 默认名称可通过构建期环境变量 NEXT_PUBLIC_APP_NAME 覆盖,
 * 所有展示应用名称的位置必须引用本模块, 不在组件内硬编码。
 */
const DEFAULT_APP_NAME = 'ThxBro'

const configuredName = process.env.NEXT_PUBLIC_APP_NAME?.trim()

/** 应用主名称 */
export const APP_NAME = configuredName || DEFAULT_APP_NAME

/** 智能体昵称(对话中展示) */
const DEFAULT_APP_NICKNAME = 'ThxBro'

const configuredNickname = process.env.NEXT_PUBLIC_APP_NICKNAME?.trim()

/** 智能体昵称(后台运行期配置优先, 此处为构建期兜底) */
export const APP_NICKNAME = configuredNickname || DEFAULT_APP_NICKNAME

/** 桌面端/助手形态名称 */
export const APP_ASSISTANT_NAME = `${APP_NAME}助手`

/** 官方仓库地址(关于面板与帮助菜单共用单一事实源) */
export const REPOSITORY_URL = 'https://github.com/chairc/ThxBro'
