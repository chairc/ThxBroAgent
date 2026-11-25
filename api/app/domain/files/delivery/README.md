# domain/files/delivery

文件交付协调器：串联交付扫描、校验与回传。

## 目录结构

```text
delivery/
├── __init__.py  # 包入口
└── delivery_coordinator.py  # 7.0巨类拆分(AgentTaskRunner → 协作组件)第一组件: 文件交付链。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `delivery_coordinator.py` | 7.0巨类拆分(AgentTaskRunner → 协作组件)第一组件: 文件交付链。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/files/README.md](../README.md)
