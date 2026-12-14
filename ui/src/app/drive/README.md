# 文件库公开路由（app/drive）

文件库外链的免登录访问路由，令牌即凭证。

## 目录内容

| 文件 | 职责 |
|---|---|
| `public/[token]/page.tsx` | 外链公开页 `/drive/public/[token]`：仅渲染 `PublicShareView`，密码校验与下载走后端公开接口 |

## 依赖边界

- 仅依赖 `@/components/library/public-share-view`；不引入登录态组件、导航或权限钩子。
- 后端公开接口受 `library` 与 `library_share_link` 双开关保护，关闭时路由返回 404，页面展示无效提示。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
