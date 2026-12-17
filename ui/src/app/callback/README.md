# 统一回调路由（app/callback）

`/callback` 登录/关联回调页，公开路径（不挂侧栏），已登录用户也可在此完成第三方账号关联。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 从 URL 提取 `code` / `state`：按 `sessionStorage` 中的 `third_party_pending` 分流 OIDC 或第三方回调；登录成功写 Token 并跳首页，关联成功回 `/?settings=profile`；第三方首次登录原地展示邮箱验证码与建号表单，补验证成功后登录 |

## 依赖边界

- 依赖 `@/providers/auth-provider` 的 `handleSSOCallback` / `handleThirdPartyCallback` / `completeThirdPartyRegistration` 与 `@/lib/api/auth`，不直接拼请求。
- 公开路径在 `layout-client.tsx` 中不渲染左侧面板；不依赖登录态即可打开。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
pnpm lint:i18n
```
