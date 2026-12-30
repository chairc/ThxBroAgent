# 构建期配置（lib/config）

前端构建期（`NEXT_PUBLIC_*`）品牌配置的单一事实源，供布局与 Provider 展示应用名。

## 目录内容

| 文件 | 职责 |
|---|---|
| `app-config.ts` | `APP_NAME` / `APP_NICKNAME` / `APP_ASSISTANT_NAME`：读取 `NEXT_PUBLIC_APP_NAME`、`NEXT_PUBLIC_APP_NICKNAME`，缺省回落内置品牌名；`REPOSITORY_URL` 统一官方仓库地址 |

## 模块入口

- `APP_NAME`、`APP_NICKNAME`、`APP_ASSISTANT_NAME`、`REPOSITORY_URL`（常量，无副作用）。

## 依赖边界

- 纯常量模块，不导入任何内部模块，不读取运行时接口。
- 与 `components/chat/session-detail-view` 等展示位置共享；组件内不得再硬编码应用名。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
