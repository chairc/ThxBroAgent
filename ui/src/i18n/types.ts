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
 * 字典类型
 *
 * `en-US` 源字典是唯一类型基准: 键集合与 zh-CN 译文必须完全一致,
 * 缺失或多出键在 `tsc` 阶段即报错, 无需运行时兜底。
 */
import type { messages as sourceMessages } from './messages/en-US'

/** 消息键: en-US 源字典的扁平键联合(形如 `域.组件.语义`) */
export type MessageKey = keyof typeof sourceMessages

/** 译文字典形状: 键与源字典一致, 值统一为字符串 */
export type Messages = { readonly [K in MessageKey]: string }

/** 插值参数(占位符 `{name}` 会被替换为字符串形式) */
export type MessageParams = Record<string, string | number>
