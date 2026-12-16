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

import {SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS} from '@/components/ui/sidebar'

export function ChatHeader() {
  // 高度与会话详情页 header 对齐: 标题行(text-lg 28px)+副标题(text-xs 16px)+py-2 共 60px,
  // 本页仅一行按钮(28px), 用 py-4 得到同样的 60px 内容高度
  return (
    <header className="flex justify-between items-center w-full py-4 px-4 z-50">
      {/* 左侧操作&logo */}
      <div className="flex min-h-7 items-center gap-2">
        {/* 面板操作按钮: 左上角常驻, 展开/收起左侧面板 */}
        <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS}/>
      </div>
    </header>
  )
}
