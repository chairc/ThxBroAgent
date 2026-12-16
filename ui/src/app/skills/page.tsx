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

import { SkillManager } from '@/components/skills/skill-manager'

/**
 * 技能中心
 *
 * 入口: 左侧边栏「技能」(Alt+J)。统一管理个人技能、系统技能、安装/收藏，
 * 支持上传技能包与版本回滚。
 */
export default function SkillsPage() {
  return <SkillManager />
}
