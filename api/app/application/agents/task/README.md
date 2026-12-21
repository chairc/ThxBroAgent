# agents/task

任务工厂与任务启动

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
factory.py
launcher.py
credit_accumulator.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `factory.py` | `TaskFactoryMixin` | 任务工厂 mixin：按会话创建 Task（意图分流、沙箱获取、Runner 装配、模型解析后积分额度预检、积分用量累加器构建） |
| `launcher.py` | `TaskLaunchMixin` | 任务启动 mixin：后台创建任务、投递消息、启动执行与启动埋点；积分额度错误（49002/49003）收敛 |
| `credit_accumulator.py` | `CreditUsageAccumulator` | 本轮 LLM 用量 → 积分/每轮明细累加器（sink 同步累加并透传模型倍率与模型级缓存权重，flush 时写每轮 token 明细；积分开关开启时同时扣减，失败不阻断） |

## 依赖

- 跨业务域：`bots`、`errors`、`memory`、`sessions`、`skills`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
