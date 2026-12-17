# 账号恢复路由（app/recovery）

`/recovery` 公开的账号注销恢复页，不依赖登录态（注销受理后账户冻结、旧令牌失效）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 用原已验证邮箱获取一次性验证码并在恢复期内取消注销；发送验证码接口对任意邮箱返回同一形态，页面不据此判断账号是否存在 |

## 依赖边界

- 依赖 `@/lib/api/auth` 的公开恢复接口、`@/components/toggles/*` 与 `@/i18n`；不引入登录态 Provider 或侧栏。
- 公开路径，布局层不渲染左侧面板。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
pnpm lint:i18n
```
