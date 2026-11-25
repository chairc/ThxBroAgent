# infrastructure/external/sandbox

沙箱实现与调度：Docker/本地节点、预热池、清理、Standalone/Swarm。

## 目录结构

```text
sandbox/
├── __init__.py  # 包入口
├── docker_sandbox.py  # Docker 沙箱组合入口与端口属性
├── docker_sandbox_lifecycle.py  # 容器生命周期、健康检查与连接建立
├── docker_sandbox_files.py  # 容器文件操作
├── docker_sandbox_process.py  # 命令执行与进程控制
├── docker_sandbox_support.py  # 创建并发控制与共享状态
├── local_node_sandbox.py  # 本地节点沙箱 —— 执行环境第二后端(local_node, 对标Manus My Computer)
├── runtime_config.py  # 沙箱运行时安全配置生成(S2安全纵深)
├── sandbox_cleanup.py  # 沙箱孤儿容器自动清理器
├── sandbox_pool.py  # 并发优化: 沙箱预热池 — 预创建待命沙箱,消除冷启动延迟
├── scheduler.py  # 沙箱调度后端协议与数据结构
├── scheduler_factory.py  # 沙箱调度后端工厂(单例 + 懒初始化)
├── standalone_scheduler.py  # 单机 Docker 调度后端(Standalone模式)
└── swarm_scheduler.py  # Docker Swarm 多宿主调度后端
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `docker_sandbox.py` | 实现 `Sandbox` 端口并组合 Docker 沙箱内部职责 |
| `docker_sandbox_lifecycle.py` | 容器创建、销毁、休眠唤醒、健康检查和浏览器连接 |
| `docker_sandbox_files.py` | 沙箱文件读写、检索、上传和下载 |
| `docker_sandbox_process.py` | 命令执行、shell 输出与进程控制 |
| `docker_sandbox_support.py` | 创建信号量、主机名缓存和共享常量 |
| `local_node_sandbox.py` | 本地节点沙箱 —— 执行环境第二后端(local_node, 对标Manus My Computer) |
| `runtime_config.py` | 沙箱运行时安全配置生成(S2安全纵深) |
| `sandbox_cleanup.py` | 沙箱孤儿容器自动清理器 |
| `sandbox_pool.py` | 并发优化: 沙箱预热池 — 预创建待命沙箱,消除冷启动延迟 |
| `scheduler.py` | 沙箱调度后端协议与数据结构 |
| `scheduler_factory.py` | 沙箱调度后端工厂(单例 + 懒初始化) |
| `standalone_scheduler.py` | 单机 Docker 调度后端(Standalone模式) |
| `swarm_scheduler.py` | Docker Swarm 多宿主调度后端 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
