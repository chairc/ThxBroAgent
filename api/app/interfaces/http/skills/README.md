# interfaces/http/skills

技能中心路由：列表/详情/版本/安装/收藏/上传/提炼。

## 目录结构

```text
skills/
├── __init__.py  # 包入口
└── skill_catalog_routes.py  # 技能中心路由 - 统一技能列表/详情/版本/安装/收藏/上传/对话提炼
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `skill_catalog_routes.py` | 技能中心路由 - 统一技能列表/详情/版本/安装/收藏/上传/对话提炼 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务或 `bootstrap/wiring` 装配入口注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
