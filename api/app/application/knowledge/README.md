# knowledge

知识库文档管理、分块与检索用例

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `KnowledgeService` | 知识库应用服务: 库/文档/分块生命周期 + FTS检索 |

## 依赖

- 跨业务域：`errors`、`drive`（可选云空间配额）
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/knowledge.py`、`app/domain/agents/tools/knowledge.py`、`app/interfaces/http/knowledge/knowledge_routes.py`、`app/interfaces/schemas/knowledge/knowledge.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`service.py` 新增和编辑分块沿用导入策略。正文变更后重建索引覆盖手动词元，同文档共享父块同步，候选数量按 fetch_k 返回。
