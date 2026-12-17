# 前端静态配置（src/config）

应用级静态配置：推荐问题与 SSO 路由常量，不包含密钥或环境地址。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `app.config.ts` | `getSuggestedQuestions()`：按当前界面语言从 `@/i18n` 解析推荐问题；`SSO_CONFIG`：登录页与回调页路由常量（IdP 地址与回调由后端统一配置） |

## 依赖边界

- 依赖 `@/i18n` 的字典与语言解析；不读取环境变量中的敏感值。
- 与 `@/lib/config`（构建期品牌配置）区分：本目录放界面静态配置，品牌名/昵称走构建期配置。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
