# 沙箱接口 Schema（sandbox/app/interfaces/schemas）

沙箱各端点的请求/响应 Pydantic 模型，同时作为 OpenAPI 契约与 `api` 侧契约测试的基准。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `base.py` | 统一响应包装 `{code, msg, data}` |
| `file.py` | 文件操作请求/响应模型 |
| `shell.py` | Shell 执行、输出读取与进程控制模型 |
| `python_kernel.py` | Python 内核执行请求/响应模型 |
| `supervisor.py` | Supervisor 状态与超时计时器模型 |

## 依赖边界

- 仅依赖 Pydantic，不依赖业务服务；字段新增需可选并有默认值，保持向后兼容。
- 端点模型变更后需刷新 OpenAPI 契约快照。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
