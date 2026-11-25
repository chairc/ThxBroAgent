# agents/lifecycle

会话与沙箱生命周期

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
sandbox.py
session.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `sandbox.py` | `SandboxLifecycleMixin` | 沙箱生命周期 mixin：会话沙箱的 TTL 注册、取消、休眠与销毁 |
| `session.py` | `SessionLifecycleMixin` | 会话收尾 mixin：错误落库、未读清零、僵尸会话恢复、停止会话与终局通知 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
