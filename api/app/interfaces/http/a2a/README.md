# interfaces/http/a2a

A2A 入站协议路由。

## 目录结构

```text
a2a/
├── __init__.py  # 包入口
└── a2a_inbound_routes.py  # A2A 入站协议路由（U5）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a_inbound_routes.py` | A2A 入站协议路由（U5） |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务注入。
- 失败卡片的 `hint`/`suggested_action` 由 `failure_guidance.inbound_suggestion` 生成，
  语言按 `X-Locale` > `Accept-Language` 解析（`I18N_MODE=off` 时恒为中文）。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
