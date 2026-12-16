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
 * @novnc/novnc 主入口类型声明
 *
 * 官方 @types/novnc__novnc 仅声明了子路径模块 @novnc/novnc/lib/rfb，
 * 但运行时包的主入口 @novnc/novnc 导出 RFB 类（NoVncClient 的旧名称）。
 * 此声明补齐主入口的类型，使 TypeScript 编译通过。
 */
declare module '@novnc/novnc' {
  import NoVncClient from '@novnc/novnc/lib/rfb'
  export default NoVncClient
}
