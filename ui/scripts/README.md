# ui/scripts（前端检查脚本）

前端 CI/本地检查脚本，由 `ui/package.json` 的 npm scripts 调用。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `check-i18n.mjs` | i18n 中文残留扫描：检查组件与业务模块中硬编码中文，白名单须写明理由；对应 `pnpm lint:i18n` |

## 使用

```bash
cd ui
pnpm lint:i18n
```

## 约束

- 脚本为 Node ESM（`.mjs`），改动需携带 Apache 2.0 许可文件头。
- 新增白名单条目必须写明理由，不得为绕过检查批量放行。

## 相关

- [ui/README.md](../README.md)
- [docs/03-frontend-development.md](../../docs/03-frontend-development.md)
