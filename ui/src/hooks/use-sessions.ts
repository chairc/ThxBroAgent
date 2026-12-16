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
 * 会话列表 Hook
 *
 * 数据与 SSE 连接由 SessionsProvider 管理（放置在 root layout 中），
 * 本文件仅做 re-export，保持已有组件的 import 路径不变。
 */
export { useSessions } from '@/providers/sessions-provider'
