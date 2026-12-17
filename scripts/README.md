# scripts（仓库运维脚本）

沙箱清理、Docker Compose 快捷封装与 Swarm 初始化等运维辅助脚本，同时提供 bash 与 PowerShell 版本。

## 目录内容

| 脚本 | 职责 |
| --- | --- |
| `cleanup-sandbox.sh` / `cleanup-sandbox.ps1` | 清理残留沙箱容器（先停 API，避免预热池继续创建） |
| `install-cleanup-task.sh` / `install-cleanup-task.ps1` | 安装定时清理任务（cron / Windows 计划任务） |
| `dc.sh` / `dc.ps1` | Docker Compose 快捷封装：统一带根 `.env` 与 `docker/` 下编排文件 |
| `swarm-init.sh` / `swarm-init.ps1` | Docker Swarm 集群初始化引导（overlay 网络、节点准备） |

## 使用约定

- 在仓库根目录执行；Compose 命令必须显式带 `--env-file .env`。
- 脚本与 `deploy.sh` / `deploy.ps1` 互补：部署脚本负责构建与启动，本目录脚本负责日常运维。
- 新增脚本需携带 Apache 2.0 许可文件头（见 `LICENSE` 附录），并同步本 README 与 [docs/06-project-structure.md](../docs/06-project-structure.md)。

## 相关文档

- [docker/README.md](../docker/README.md)：容器编排、镜像构建与日常运维
- [部署配置指南](../部署配置指南.md)：部署、配置与故障排查单一事实源
