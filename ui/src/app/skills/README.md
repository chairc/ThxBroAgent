# 技能中心路由（app/skills）

`/skills` 技能中心页入口。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 渲染 `SkillManager`（个人技能、系统技能、安装/收藏、上传与版本回滚；权限门控在组件内） |

## 依赖边界

- 仅依赖 `@/components/skills/skill-manager`。
- 页面访问受 `FrontendRouteGuard`（`asset.skill.read`）与组件内三态门控（`asset.skill.read/write`）保护；业务接口仍由登录态 + owner/ACL 校验。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/skills
pnpm exec tsc --noEmit
pnpm lint:i18n
```
