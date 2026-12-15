# 身份领域测试

覆盖身份领域模型及其持久化映射契约的测试。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_user_contact.py` | 已验证联系方式模型 |
| `test_access_resolver.py` | 有效权限解析：角色并集去重排序、超管全量、空授予 |
| `test_permission_surface.py` | 权限码作用面判定纯函数（`admin` / `organization` / `business` / `retired`） |

