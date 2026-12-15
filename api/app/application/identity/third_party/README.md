# identity/third_party

第三方账号登录、绑定与解绑用例

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `ThirdPartyLoginService` | 编排 state/PKCE 一次性校验、回调限流、平台适配器调用、本地用户开通与绑定/解绑保护；首次登录需补联系方式验证时返回 `ThirdPartyRegistrationRequiredResult` |

## 依赖

- 跨业务域：`errors`、`app_config`、`registration`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/identity.py`、`app/interfaces/http/identity/third_party_routes.py`、`tests/app/application/identity/test_third_party_login_service.py`

## 扩展指引

- 第三方平台差异全部由 `domain/ports/identity/third_party.py` 的 `ThirdPartyAuthProvider` 适配器承担，本服务不出现平台名分支。
- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
