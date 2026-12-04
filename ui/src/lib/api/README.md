# API 客户端

后端接口的类型化 HTTP 客户端。`authApi` 提供可用注册方式、邮箱验证码挑战（`requestRegistrationChallenge`）、邮箱注册与邮箱密码登录，同时保留既有认证流程，包括第三方首次登录联系方式补验证（`requestThirdPartyRegistrationChallenge` / `completeThirdPartyRegistration`）以及自助账号注销与公开恢复（`getAccountDeletionImpact`、`requestAccountDeletionChallenge`、`requestAccountDeletion`、`requestAccountDeletionRecoveryChallenge`、`cancelAccountDeletion`）。`adminApi` 覆盖待注销审核（`listPendingDeletions` / `cancelPendingDeletion`）。`adminApi.createUser` 使用只写初始密码创建用户；`configApi` 暴露登录/注册方式与受保护的 SMTP 设置，供超级管理员配置。
