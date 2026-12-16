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
 * 应用名称统一配置(桌面端单一事实源)
 *
 * 默认取 package.json 的 productName(安装包/快捷方式同名),
 * 可通过环境变量覆盖: TB_APP_NAME(主名称) / TB_APP_ASSISTANT_NAME(助手形态名称)。
 * 其余代码与静态 HTML 均从本模块取值, 不硬编码品牌名称。
 */
const pkg = require('./package.json')

const APP_ASSISTANT_NAME = (
  process.env.TB_APP_ASSISTANT_NAME || pkg.productName || 'ThxBro助手'
).trim()

/** 应用昵称: 未显式配置时从助手形态名称去掉"助手"后缀派生 */
const APP_NICKNAME = (
  process.env.TB_APP_NICKNAME || APP_ASSISTANT_NAME.replace(/助手$/, '')
).trim()

/** 主名称: 未显式配置时从助手形态名称去掉"助手"后缀派生 */
const APP_NAME = (
  process.env.TB_APP_NAME || APP_ASSISTANT_NAME.replace(/助手$/, '')
).trim()

module.exports = { APP_NAME, APP_NICKNAME, APP_ASSISTANT_NAME }
