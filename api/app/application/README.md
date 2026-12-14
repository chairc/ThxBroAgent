# application 应用层

用例编排层：承接接口请求，编排领域规则与端口调用，不写 HTTP 协议转换，不直接操作数据库。

依赖方向：`interfaces → application → domain ← infrastructure`；组合根 `bootstrap/` 负责装配。

目录形态与命名规范见 [APPLICATION_LAYOUT.md](../../../.specs/APPLICATION_LAYOUT.md)。

## 业务域

| 域 | 形态 | 说明 |
| --- | --- | --- |
| [`a2a/`](./a2a/README.md) | 单服务 | A2A 入站请求编排：接收外部 Agent 调用，完成鉴权、幂等与会话执行转入 |
| [`admin/`](./admin/README.md) | 资源型 | 系统管理用例：用户、资产处置、MCP/A2A、权限、用量与系统设置 |
| [`agents/`](./agents/README.md) | 流程型 | 会话级 Agent 编排：会话锁、任务创建与恢复、上下文与工具装配、事件流 |
| [`app_config/`](./app_config/README.md) | 单服务 | 应用运行时配置读写与公开视图 |
| [`automation/`](./automation/README.md) | 能力型 | 自动化任务：定时/模板任务、Webhook 与 MCP 事件触发、例程与执行历史 |
| [`bots/`](./bots/README.md) | 能力型（无门面） | Bot 注册、管理、运行时配置与群聊编排 |
| [`errors/`](./errors/README.md) | 横切模块 | 应用层业务异常类型，供各层统一捕获与映射 |
| [`files/`](./files/README.md) | 单服务 | 文件上传、读取、同步与展示用例 |
| [`drive/`](./drive/README.md) | 单服务 | 文件库树节点、重命名/移动、级联删除与云空间用量 |
| [`identity/`](./identity/README.md) | 能力型（无门面） | 用户账号、OIDC 单点登录与 MCP 服务级令牌 |
| [`knowledge/`](./knowledge/README.md) | 单服务 | 知识库文档管理、分块与检索用例 |
| [`memory/`](./memory/README.md) | 能力型（无门面） | 用户记忆读写与记忆抽取 |
| [`organization/`](./organization/README.md) | 单服务 | 组织控制台用例：组织信息、成员、组织角色与组织权限目录（独立于 admin） |
| [`projects/`](./projects/README.md) | 单服务 | 项目空间管理用例 |
| [`sessions/`](./sessions/README.md) | 能力型（无门面） | 会话生命周期、派生、召回、唤醒、任务台账与 Worker 会话 |
| [`skills/`](./skills/README.md) | 单服务 | 技能目录、Skill 包管理与提示词注入 |
| [`status/`](./status/README.md) | 单服务 | 健康检查与运行状态查询 |
| [`user_services/`](./user_services/README.md) | 单服务 | 用户级外部服务配置的读写与校验 |

## 目录约定

1. 包根只允许 `__init__.py`、`service.py`、`base.py`、`constants.py`、`models.py`。
2. 单服务域直接收敛为 `service.py`；多能力域按能力建子包，每个子包保留一个可独立构造的主类。
3. 有跨能力编排时 `service.py` 做门面（装配 + 委托）；无跨能力编排不建转发门面。
4. 跨业务域只依赖对方 `service.py`，禁止引用对方子包内部模块。
5. 应用层不得依赖 `interfaces/`、`infrastructure/` 或 `bootstrap/`；运行期能力经 `domain/ports/runtime` 端口由组合根注册。

## 新增代码放哪里

| 场景 | 位置 |
| --- | --- |
| 新增业务用例 | 对应域的 `service.py` 或能力子包主类 |
| 新增请求/响应模型 | 对应域的 `models.py` |
| 新增域内共享依赖 | 对应域的 `base.py` |
| 新增跨域能力 | 先确认是否属于已有域；确属新域时才新建业务域包 |

## 独立脚本

应用层通过 `app.domain.ports.runtime.providers` 调用 Redis、LLM、缓存失效等能力，
实现由 `bootstrap/wiring/runtime.py` 在导入时注册。不经 `app.main` 启动的脚本
（如 `api/scripts/`）必须**先**完成组合根装配，再调用应用层服务：

```python
import app.bootstrap.wiring  # noqa: F401  注册运行期能力实现

from app.application.knowledge.service import KnowledgeService
```

未导入时会抛 `RuntimeError: 运行期能力提供者未注册`。详见 `api/README.md` 的「独立脚本」。

## 校验

```bash
cd api
uv run python -m compileall -q app
uv run python -m pytest -q
```
