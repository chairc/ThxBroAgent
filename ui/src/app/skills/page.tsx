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
