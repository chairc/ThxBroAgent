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
 * 用户设置 API: ThxBro 回复风格与人设(设置-个性化)
 *
 * 只读写当前登录用户自己的设置, 用户身份由后端从令牌解析;
 * 未登录时接口返回 401, 由面板降级为登录提示。
 */
import { get, put } from './fetch'
import type { AssistantStyleSettings, AssistantStyleUpdateParams } from './types'

const BASE = '/user-settings/assistant-style'

export const userSettingsApi = {
  /** 读取当前用户风格设置(未保存过时返回默认值) */
  getAssistantStyle: () => get<AssistantStyleSettings>(BASE),
  /** 按传入字段更新风格设置, 缺省字段保持原值 */
  updateAssistantStyle: (params: AssistantStyleUpdateParams) =>
    put<AssistantStyleSettings>(BASE, params),
}
