# Bot 配置与入站（lib/bots）

Bot 版本级 budget / approval 配置的表单模型，以及 A2A 入站调用示例的鉴权头生成。

## 目录内容

| 文件 | 职责 |
|---|---|
| `bot-config-form.ts` | 表单模型与校验：空值=继承全局默认、数值边界、审批规则去重、只构建显式覆盖键、变更预览文案 |
| `bot-inbound.ts` | 按凭证类型（bearer / api_key / hmac）生成 curl 鉴权头示例 |

## 模块入口

- 配置表单：`budgetFormFromConfig` / `approvalFormFromConfig` / `validateBudgetForm` / `validateApprovalForm` / `buildBudgetConfig` / `buildApprovalConfig` / `diffRuntimeConfig` / `displayWithInheritance`。
- 入站示例：`buildInboundAuthHeaderLines`。

## 依赖边界

- 依赖 `@/i18n`；不直接调用后端，保存由 `@/lib/api/bots` 负责。
- 表单语义须与后端 U7 运行时继承规则一致，新增字段先确认后端契约。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
