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
 * 技能卡片图标映射(共享): 技能名关键词→语义lucide图标+稳定配色
 *
 * 供管理端系统技能卡片与用户端系统技能只读分区复用,
 * 视觉风格对齐主流智能体技能市场(彩色圆角图标块)。
 */
import {
  Code2,
  Database,
  FileText,
  Globe,
  Mail,
  Map as MapIcon,
  Music,
  Palette,
  Sparkles,
  Video,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

/** 技能图标映射: 名称关键词→语义图标, 未命中回退Sparkles */
export function resolveSkillIcon(name: string): LucideIcon {
  const n = name.toLowerCase()
  if (/(pdf|pptx|xlsx|powerpoint|word|office|doc|markdown|report)/.test(n)) return FileText
  if (/(design|infographic|diagram|slide|ppt)/.test(n)) return Palette
  if (/(video|manim|ascii|youtube)/.test(n)) return Video
  if (/(music|song|audio|spectro)/.test(n)) return Music
  if (/(web|browser|url|monitor|news|arxiv|search)/.test(n)) return Globe
  if (/(code|codex|claude)/.test(n)) return Code2
  if (/(data|finance|keyword)/.test(n)) return Database
  if (/(mail|email|himalaya)/.test(n)) return Mail
  if (/(map|geo)/.test(n)) return MapIcon
  return Sparkles
}

/** 图标底色候选(按名称稳定散布轮换, 卡片视觉差异化) */
const _ICON_TONE_CLASSES = [
  'bg-primary/10 text-primary',
  'bg-blue-500/10 text-blue-600',
  'bg-emerald-500/10 text-emerald-600',
  'bg-amber-500/10 text-amber-600',
  'bg-violet-500/10 text-violet-600',
  'bg-rose-500/10 text-rose-600',
] as const

export function resolveSkillIconTone(name: string): string {
  let hash = 0
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0
  return _ICON_TONE_CLASSES[hash % _ICON_TONE_CLASSES.length]
}
