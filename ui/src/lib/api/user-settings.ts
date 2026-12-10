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
