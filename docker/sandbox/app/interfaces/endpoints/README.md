# 沙箱 HTTP 端点（sandbox/app/interfaces/endpoints）

沙箱 REST 端点，按能力拆分为文件、Shell、Python 内核与 Supervisor 四组，由 `routes.py` 聚合注册。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `routes.py` | 路由聚合入口：注册各子路由并挂在 `/api` 前缀下 |
| `file.py` | 文件读取/写入/替换/搜索/查找/上传/下载/存在性校验/删除 |
| `shell.py` | Shell 命令执行、输出读取、等待进程、交互输入与终止进程 |
| `python_kernel.py` | Python 内核预热执行（fork 预加载常用库，超时隔离） |
| `supervisor.py` | Supervisor 进程状态查询、启停控制与空闲销毁超时计时器管理 |

## 依赖边界

- 仅做参数校验与协议转换，调用 `app/services/*`；端点签名与请求/响应模型同时导出到 OpenAPI 契约快照。
- 修改端点路径/方法/请求响应结构后，必须重新运行 [scripts/export_openapi.py](../../../scripts/export_openapi.py) 更新契约快照。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
