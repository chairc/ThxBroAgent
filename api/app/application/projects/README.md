# projects

项目空间管理用例

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `ProjectService` | 项目应用服务: 项目CRUD + 会话归属(把对话移入/移出项目) |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/projects.py`、`app/interfaces/http/projects/project_routes.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`service.py` 在同一写事务中检查归属并锁定项目，移动、重命名、删除共用规则。
