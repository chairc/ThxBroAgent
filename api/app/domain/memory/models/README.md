# domain/memory/models

用户长期记忆与记忆系统配置模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── memory_config.py  # 记忆系统统一配置 - 管理压缩/截断/KeyFact等阈值
├── user_memory.py  # 用户长期记忆领域模型(L2, 双形态升级方案轨道三M1)
└── memory/  # 记忆压缩/截断/KeyFact 等阈值配置。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `memory_config.py` | 记忆系统统一配置 - 管理压缩/截断/KeyFact等阈值；配置段与环境变量由组合根经运行期能力端口提供，领域侧保留默认值与非法输入降级语义 |
| `user_memory.py` | 用户长期记忆领域模型(L2, 双形态升级方案轨道三M1) |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`memory/`](./memory/README.md) | 记忆压缩/截断/KeyFact 等阈值配置。 |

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
- 上层包：[domain/memory/README.md](../README.md)
