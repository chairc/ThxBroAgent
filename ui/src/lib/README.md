# 前端纯逻辑层（lib）

`ui/` 下不含 React 渲染的纯逻辑与浏览器侧辅助函数，按功能域分目录；组件通过 `@/lib/<域>/<模块>` 直接导入具体文件（无 barrel 聚合出口）。

## 目录内容

| 路径 | 职责 |
|---|---|
| `api/` | API 客户端：`fetch` 封装、鉴权、会话/文件/知识库/资料库等接口与共享类型（结构未调整） |
| `session/` | 会话运行态、SSE 事件归一化与时间线、轮次派生（等待状态、完成核对、交付凭据、完成未读） |
| `chat/` | 聊天输入草稿与群协作成员状态 |
| `files/` | 附件收集、预览类型判定与文件同步徽标 |
| `local/` | 本地节点作用域、目录授权观测、沙箱路径净化、VNC WebSocket 地址 |
| `bots/` | Bot 版本配置表单模型与 A2A 入站鉴权示例 |
| `labels/` | 领域标签词表（会话运行态/账本状态、任务类型）及其双语言测试 |
| `identity/` | 管理端身份域纯逻辑：CSV 序列化/解析与浏览器下载（用户/组织/角色/权限导入导出共用） |
| `access/` | 前台路由访问控制：路径 → asset 读码规则表与访问判定（供 `FrontendRouteGuard` 与快捷键过滤复用） |
| `ui/` | 界面偏好与浏览器交互辅助（动效、主题过渡、快捷键、剪贴板、通知、effect 调度） |
| `config/` | 构建期品牌配置（应用名 / 智能体昵称） |
| `utils/` | 跨域基础工具：`cn()` 类名合并、相对时间格式化、文件大小格式化、`runSequential()` 顺序批量执行（`index.ts` 为 `@/lib/utils` 的解析目标） |
| `plan-labels.ts` / `plan-exemption.ts` | 计划与权益本地化键映射；超管/平台管理员套餐豁免角色判定（与服务端 `plan_exemption.py` 对齐） |

## 模块入口

- 无统一出口，导入方按需引用具体模块（如 `@/lib/session/session-events`）。
- `utils/` 用 `index.ts` 承接 `components.json` 的 `aliases.utils`（`@/lib/utils`）：路径别名保持不变，shadcn CLI 若按文件路径解析 `@/lib/utils` 需注意此处是目录。

## 依赖边界

- 允许依赖：`@/i18n`（`translate` / `resolveClientLocale`）、`@/lib/api`（接口与类型）、第三方纯逻辑库。
- 不得导入 `@/app`、`@/providers`；仅 `session/wait-status.ts` 复用 `@/components/chat/tool-use/utils` 的工具名文案，属既有耦合，新增代码不应扩大此类反向依赖。
- 用户可见文案统一走 `@/i18n` 字典键，不在模块内新增中文字面量。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
