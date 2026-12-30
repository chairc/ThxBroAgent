# ui/scripts（前端检查脚本）

前端 CI/本地检查脚本，由 `ui/package.json` 的 npm scripts 调用。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `check-complexity.mjs` | 新改代码复杂度门禁：TypeScript AST 近似统计函数复杂度（≤20）与控制流嵌套（≤4），默认检查 git 新增的 `src` 非测试源码，也可显式传文件/目录；对应 `pnpm lint:complexity`；存量热点按 spec 逐项评估 |
| `check-i18n.mjs` | i18n 中文残留扫描：检查组件与业务模块中硬编码中文，白名单须写明理由；对应 `pnpm lint:i18n` |
| `theme-css.mjs` | 主题门禁共用模块：解析 `globals.css` 顶层变量块、读取主题注册表与首屏脚本、OKLCH → sRGB 与 WCAG 对比度计算 |
| `check-theme-tokens.mjs` | 主题 token 完整性：各主题块键集合与 `:root` 一致、值可解析、主题块位于 `.dark` 之后、默认主题色卡块与基线逐值一致、首屏脚本白名单与注册表一致、桥接层（若存在）只覆盖 `--color-*` |
| `check-theme-contrast.mjs` | 主题对比度门禁：24 项前景/背景组合 × 4 套主题 × 明暗，文字 ≥4.5:1、图形 ≥3:1，基线既有偏差按 spec 豁免 |
| `check-theme-palette.mjs` | 硬编码样式门禁：扫描 `src/` 的 Tailwind 调色板类、任意颜色、任意字号与任意圆角；例外必须登记在脚本内 `ALLOWLIST` 并写明理由 |

## 使用

```bash
cd ui
pnpm lint:i18n
pnpm lint:complexity  # 新增源码复杂度门禁（可显式传文件/目录）
pnpm lint:theme       # token 完整性 + 对比度门禁
```

## 约束

- 脚本为 Node ESM（`.mjs`），改动需携带 Apache 2.0 许可文件头。
- 新增白名单条目必须写明理由，不得为绕过检查批量放行。

## 相关

- [ui/README.md](../README.md)
- [docs/03-frontend-development.md](../../docs/03-frontend-development.md)
