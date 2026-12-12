# API 客户端

后端接口的类型化 HTTP 客户端。`authApi` 提供可用注册方式、邮箱验证码挑战（`requestRegistrationChallenge`）、邮箱注册与邮箱密码登录，同时保留既有认证流程，包括第三方首次登录联系方式补验证（`requestThirdPartyRegistrationChallenge` / `completeThirdPartyRegistration`）以及自助账号注销与公开恢复（`getAccountDeletionImpact`、`requestAccountDeletionChallenge`、`requestAccountDeletion`、`requestAccountDeletionRecoveryChallenge`、`cancelAccountDeletion`）。`adminApi` 覆盖待注销审核（`listPendingDeletions` / `cancelPendingDeletion`）。`adminApi.createUser` 使用只写初始密码创建用户；`configApi` 暴露登录/注册方式与受保护的 SMTP 设置，供超级管理员配置。`userSettingsApi` 读写当前登录用户的个性化偏好（`/user-settings/assistant-style` 的回复语气与人设），用户身份由后端从令牌解析。

`fetch.ts` 增量处理跨块 CRLF。`fetch.sse.test.ts` 逐字节验证三种行尾、UTF-8 以及末尾无空行的旧载荷。

`types.ts` 补齐事件触发类型和等待执行状态。SSE 测试在每个字节位置拆分同一份样本，比较双块和逐字节输入的解析结果。
