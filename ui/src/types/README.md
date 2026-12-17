# 类型补充声明（src/types）

第三方库与桌面壳全局注入的最小 TypeScript 类型声明，仅放类型，不含运行时代码。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `novnc.d.ts` | 补齐 `@novnc/novnc` 主入口 `RFB` 类型（官方类型仅声明子路径模块） |
| `app-web.d.ts` | 桌面端主窗 preload（`web-preload.js`）注入的 `window.appWeb` 能力面声明（仅桌面壳上下文存在，浏览器/SSR 下为 `undefined`） |

## 依赖边界

- 纯类型声明，不引入运行时依赖；`appWeb` 能力变更需与 `desktop/app/web-preload.js` 同步。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
```
