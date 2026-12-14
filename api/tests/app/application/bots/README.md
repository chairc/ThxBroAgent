# bots 应用测试

覆盖 Bot 管理面服务的权限判断与版本读取行为。

## 目录内容

- `test_management_service.py`：验证管理员对他人 Bot 的只读查看（版本列表）放行，普通用户无授权仍被拒绝。
- `test_registry_service.py`：验证 Bot 目录返回属主用户名/显示名，无属主时字段为空。
