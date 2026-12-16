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
 * 系统设置 API
 *
 * - GET  /app-config/ui          公开(免鉴权): 平台名称/LOGO/侧边栏显隐
 * - GET  /admin/system-settings  超级管理员: 原始覆盖项 + 生效值
 * - PUT  /admin/system-settings  超级管理员: 保存品牌/LOGO/导航/配置覆盖项
 */
import { get, put } from "./fetch";

/** 侧边栏条目显隐 */
export interface NavVisibility {
  knowledge: boolean;
  skills: boolean;
  plugins: boolean;
  more: boolean;
  more_items: Record<string, boolean>;
}

/** 侧边栏标题样式: 图标+平台名称 / 单张 Banner 图片 */
export type AppHeaderMode = 'icon' | 'banner'

/** 登录页标语行样式: 常规 / 弱化 / 强调 */
export type LoginBrandLineStyle = 'default' | 'subtle' | 'accent'

/** 登录页标语行: 文案内容 + 样式预设 */
export interface LoginBrandLine {
  text: string;
  style: LoginBrandLineStyle;
}

/** 前端运行时设置 */
export interface UiSettings {
  app_name: string;
  /** 对话中展示的智能体昵称 */
  app_nickname: string;
  app_creator: string;
  app_logo: string;
  /** 深色外观 LOGO(未配置时深色模式回退浅色 LOGO) */
  app_logo_dark: string;
  /** 侧边栏标题样式 */
  app_header_mode: AppHeaderMode;
  /** 侧边栏 Banner 图片(data URL 或 http(s) 地址) */
  app_banner: string;
  /** 深色外观 Banner(未配置时深色模式回退浅色 Banner) */
  app_banner_dark: string;
  /** 登录页标语行(内容 + 样式) */
  login_brand_lines: LoginBrandLine[];
  nav: NavVisibility;
  /** 管理端配置的默认语言(缺省 en-US) */
  default_locale?: string;
  /** 后端是否开启 i18n(缺省 false, 等价关闭态) */
  i18n_enabled?: boolean;
}

/** 管理端系统设置视图 */
export interface SystemSettingsView {
  overrides: Record<string, unknown>;
  effective: UiSettings;
}

export const systemSettingsApi = {
  /** 获取前端运行时设置(公开) */
  getUi: (): Promise<UiSettings> => get<UiSettings>("/app-config/ui"),

  /** 获取系统设置(仅超级管理员) */
  getAdmin: (): Promise<SystemSettingsView> =>
    get<SystemSettingsView>("/admin/system-settings"),

  /** 更新系统设置(仅超级管理员, 空值表示回退到 config.yaml/默认值) */
  update: (values: Record<string, unknown>): Promise<SystemSettingsView> =>
    put<SystemSettingsView>("/admin/system-settings", { values }),
};
