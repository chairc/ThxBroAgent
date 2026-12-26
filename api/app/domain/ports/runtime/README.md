# domain/ports/runtime

应用层与核心层运行期能力端口与缓存键。

## 目录结构

```text
runtime/
├── __init__.py  # 包入口
├── cache_keys.py  # 用户工具配置缓存的共享键与 TTL
└── providers.py  # 应用层运行期能力端口
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `cache_keys.py` | 用户工具配置缓存的共享键与 TTL |
| `providers.py` | 应用层与核心层运行期能力端口：运行期能力注册（Redis/UoW/LLM/回调/句柄等）与运行期配置原始来源（`config.yaml` 配置段、`context_state_block`/`tool_loading` 环境变量、`experiments.yaml`）读取 |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/external` 或 `infrastructure/storage`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
