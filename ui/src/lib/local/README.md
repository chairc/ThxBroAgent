# 本地节点与沙箱（lib/local）

桌面本地节点相关的前端纯逻辑：工作空间作用域、目录授权生效观测、沙箱路径展示净化和 VNC 连接地址。

## 目录内容

| 文件 | 职责 |
|---|---|
| `local-scope.ts` | 会话级本地作用域（审批模式 + 授权目录）：`localStorage` 读写、API 形态转换与回填 |
| `dir-auth-watch.ts` | 目录授权生效观测决策：`granted` / `waiting` / `timeout`，避免静默收敛 |
| `sandbox-path.ts` | 剥离沙箱主目录前缀，把绝对路径还原为相对路径用于展示 |
| `vnc-url.ts` | 构造会话 VNC WebSocket 地址（`?token=` 携带认证） |

## 模块入口

- 作用域：`loadScope` / `readStoredScope` / `saveScope` / `toScopePrefs` / `fromScopePrefs` / `persistScopePrefs` / `backfillScope`。
- 授权观测：`resolveDirAuthWatch`（窗口 `DIR_AUTH_WATCH_TIMEOUT_MS`）。
- 展示与连接：`sanitizeSandboxPathDisplay`、`buildVNCUrl`。

## 依赖边界

- 依赖 `@/i18n`；`vnc-url.ts` 另依赖 `@/lib/api/fetch` 读取 token 与 API 根地址。
- 只做前端判定与展示，不改后端授权状态；沙箱路径净化不改变执行侧使用的原始路径。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
