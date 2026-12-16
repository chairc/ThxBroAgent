#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""系统设置接口模型"""
from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field


class LoginBrandLine(BaseModel):
    """登录页标语行: 文案内容 + 样式预设"""
    text: str
    # default=常规 / subtle=弱化 / accent=强调
    style: Literal["default", "subtle", "accent"] = "default"


class NavVisibility(BaseModel):
    """侧边栏条目显隐"""
    knowledge: bool = True  # 知识库
    skills: bool = True  # 技能
    plugins: bool = True  # 插件
    more: bool = True  # 更多(入口)
    more_items: Dict[str, bool] = Field(default_factory=dict)


class UiSettingsResponse(BaseModel):
    """前端可见的运行时设置(品牌 + 侧边栏显隐)"""
    app_name: str
    app_nickname: str = ""
    app_creator: str
    app_logo: str = ""
    # 深色外观 LOGO / Banner(未配置时前端回退浅色版本)
    app_logo_dark: str = ""
    # 侧边栏标题样式: icon(图标+平台名称) / banner(单张 Banner 图片)
    app_header_mode: str = "icon"
    app_banner: str = ""
    app_banner_dark: str = ""
    # 登录页标语行(未配置时后端返回默认文案)
    login_brand_lines: List[LoginBrandLine] = Field(default_factory=list)
    nav: NavVisibility
    # 管理端配置的默认语言(出厂 en-US)
    default_locale: str = "en-US"
    # 后端是否开启 i18n(等价 I18N_MODE=on)
    i18n_enabled: bool = False


class SystemSettingsUpdateRequest(BaseModel):
    """系统设置更新请求(空值表示删除覆盖项, 回退 config.yaml/默认值)"""
    values: Dict[str, Any] = Field(default_factory=dict)


class SystemSettingsView(BaseModel):
    """管理端系统设置视图(原始覆盖项 + 生效值)"""
    overrides: Dict[str, Any] = Field(default_factory=dict)
    effective: UiSettingsResponse
