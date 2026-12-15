# docker/sandbox/app/services

沙箱 API 的业务执行层：文件操作、Shell 命令、Python 内核预热与 Supervisor 进程/超时管理。路由层只做协议转换，状态与进程内共享对象在此层收口。

## 目录结构

```text
services/
├── __init__.py  # 包入口
├── file.py  # 文件读写/查找/上传/校验/删除
├── python_kernel.py  # Python 内核预热（fork 继承常用库，超时隔离与降级）
├── shell.py  # Shell 会话管理、命令执行与输出读取
└── supervisor.py  # Supervisor RPC 连接与超时销毁计时器
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `file.py` | 文件读写、替换、搜索、查找、上传、校验与删除；系统目录黑名单限制递归扫描 |
| `python_kernel.py` | 基于 fork 的 Python 内核预热：预加载 pandas/numpy/openpyxl/matplotlib 等常用库，每个任务独立子进程隔离并带超时保护 |
| `shell.py` | 会话级 Shell 执行与输出缓冲，支持命令执行、输出读取与进程终止 |
| `supervisor.py` | 通过 Unix Socket XML-RPC 管理进程状态；激活/续时/取消超时销毁计时器，未激活或已取消时续时返回 `no_timeout_active` 且不重新启动计时器 |

## 依赖与边界

- 依赖 `app/core`（配置、中间件、指标）与 `app/models`、`app/interfaces/errors`；不直接处理 HTTP 协议。
- 沙箱状态仅属于当前会话/容器，禁止跨会话共享。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```

## 相关

- 上级结构：[docker/sandbox/README.md](../../README.md)
