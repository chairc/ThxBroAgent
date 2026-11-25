# domain/observability/profiling

MCP 轮询统计与 shell_execute 调用画像。

## 目录结构

```text
profiling/
├── __init__.py  # 包入口
├── poll_stats.py  # MCP 工具轮询统计收集器(批次 26)
└── shell_call_profiler.py  # shell_execute 调用画像器(Batch 40 / 方向3: 合并引导效果量化)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `poll_stats.py` | MCP 工具轮询统计收集器(批次 26) |
| `shell_call_profiler.py` | shell_execute 调用画像器(Batch 40 / 方向3: 合并引导效果量化) |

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
- 上层包：[domain/observability/README.md](../README.md)
