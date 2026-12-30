# 自动化任务组件（components/automation）

定时任务、模板任务、例程与执行历史四个子视图及表单/弹窗，由 `/automation` 页的 `TaskManagementPanel` 统一承载。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `task-management-panel.tsx` | 自动化面板容器：分段切换已配置（定时任务）/ 执行历史 / 任务模板 / 例程；按 `asset.automation.read` 门控（无读码不挂载四个子视图、零请求并提示无权限），无 `asset.automation.write` 时展示只读提示并向子视图传入 `canWrite=false` |
| `scheduled-task-list.tsx` | 定时任务列表：分页/搜索/状态筛选、启停、立即触发、编辑、删除；仅读码时隐藏写入口 |
| `template-task-list.tsx` | 任务模板列表：模板任务管理与触发；仅读码时隐藏写入口 |
| `execution-history-list.tsx` | 执行历史列表：状态/触发方式筛选、分页与详情跳转；搜索、分页使用同一查询结果 |
| `routine-list.tsx` | 例程列表：例程管理与触发；仅读码时隐藏写入口 |
| `task-session-history.tsx` | 按任务查询的执行会话历史，使用服务端 `page_size` 限制；删除确认复用 `ConfirmDialog` |
| `history-options.ts` | 执行历史与任务视图共用的状态/触发筛选选项与展示配置（含等待中状态） |
| `schedule-desc.ts` | 调度描述、日期时间与耗时格式化纯函数 |
| `attachment-uploader.tsx` | 附件上传控件（单文件上限 500MB，与后端文件模块一致） |
| `scheduled-task-form-dialog.tsx` | 定时任务创建/编辑弹窗（单一表单状态、校验与提交参数构造委派给 `scheduled-task-form-model.ts`） |
| `scheduled-task-form-model.ts` | 定时任务表单数据模型纯函数：初始值、编辑回填、按序校验与请求参数构造 |
| `scheduled-task-form-model.test.ts` | 表单初始值、回填、校验顺序与参数构造断言 |
| `template-task-form-dialog.tsx` | 模板任务创建/编辑弹窗 |
| `template-trigger-dialog.tsx` | 模板任务触发参数弹窗 |
| `routine-create-dialog.tsx` | 例程创建弹窗 |
| `task-management-panel.test.tsx` / `scheduled-task-list.test.tsx` | 面板三态门控与定时任务列表写入口门控断言 |

## 资产权限门控

- `task-management-panel.tsx` 按 `asset.automation.read` 门控：无读码不挂载四个子视图（零请求）并提示无权限；无 `asset.automation.write` 时展示只读提示并向子视图传入 `canWrite=false`。
- `scheduled-task-list.tsx` / `template-task-list.tsx` / `execution-history-list.tsx` / `routine-list.tsx` 仅读码时隐藏新建、启停、触发、编辑、删除入口。
- 权限判定经 `@/hooks/use-asset-permission`，仅作 UI 门控；业务接口仍由登录态 + owner/ACL 校验。

## 依赖边界

- 数据经 `@/lib/api/task` 等客户端模块，组件内不直接拼请求 URL。
- 用户可见文案全部来自 `@/i18n`；不依赖 `@/app` 或 admin 组件。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/automation
pnpm exec tsc --noEmit
pnpm lint:i18n
```
