/**
 * 译文字典(zh-CN)
 *
 * `satisfies Messages` 保证与 en-US 源字典键集合一致:
 * 缺键或多键都会在 `tsc --noEmit` 阶段报错。
 */
import type { Messages } from '../../types'
import { auth } from './auth'
import { adminBots } from './admin-bots'
import { adminIdentity } from './admin-identity'
import { adminIntegrations } from './admin-integrations'
import { adminModels } from './admin-models'
import { adminRelease } from './admin-release'
import { adminSkills } from './admin-skills'
import { adminSystem } from './admin-system'
import { adminUsers } from './admin-users'
import { automation } from './automation'
import { bots } from './bots'
import { chat } from './chat'
import { chatShell } from './chat-shell'
import { common } from './common'
import { errors } from './errors'
import { knowledge } from './knowledge'
import { library } from './library'
import { libMessages } from './lib'
import { memory } from './memory'
import { nav } from './nav'
import { organization } from './organization'
import { preview } from './preview'
import { projects } from './projects'
import { services } from './services'
import { sessions } from './sessions'
import { settings } from './settings'
import { skills } from './skills'
import { tasks } from './tasks'
import { uiMessages } from './ui'
import { vnc } from './vnc'

export const messages = {
  ...common,
  ...errors,
  ...nav,
  ...auth,
  ...sessions,
  ...settings,
  ...projects,
  ...chat,
  ...chatShell,
  ...knowledge,
  ...library,
  ...automation,
  ...skills,
  ...preview,
  ...services,
  ...bots,
  ...tasks,
  ...memory,
  ...vnc,
  ...uiMessages,
  ...libMessages,
  ...organization,
  ...adminUsers,
  ...adminBots,
  ...adminIdentity,
  ...adminModels,
  ...adminSystem,
  ...adminIntegrations,
  ...adminSkills,
  ...adminRelease,
} satisfies Messages
