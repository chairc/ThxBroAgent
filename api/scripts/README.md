# api/scripts（后端运维脚本）

不经 `app.main` 启动的一次性/运维脚本集合。调用应用层服务前必须先 `import app.bootstrap.wiring` 完成运行期能力注册（详见 [api/README.md](../README.md#5-独立脚本)）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `bootstrap_admin.py` | 一次性初始化本地超级管理员（幂等：不存在则创建并设 `super_admin`，已存在则提升/启用；默认不覆盖已有密码，`--reset-password` 重置；不输出密码/哈希） |
| `encrypt_credentials.py` | 一次性加密存量自建凭证（MCP `headers`、A2A `auth_config`、用户 MCP 个人 Key）；幂等，已加密且 `key_id` 匹配当前密钥的值保持不变 |
| `import_hermes_skills.py` | 将 Hermes 内置技能中通用子集转译为本项目文件技能（过滤专属工具依赖，工具名映射，支持 `--dry-run`） |
| `migrate_skills_to_db.py` | 技能迁移：`api/skills/` 文件与旧 `user_skills` 表 → 统一技能存储；按 owner+name 幂等、独立事务、支持 `--dry-run` / `--verify` |

## 使用约定

- 命令在 `api/` 目录执行（或在 API 容器内执行）。
- 涉及模型密钥的脚本依赖 `CREDENTIAL_ENCRYPTION_KEY`；缺失时按 `SECRET_KEY` 派生。
- 迁移类脚本不删除源文件，`api/skills/` 保留为迁移/回退源。
- 修改脚本后同步更新本 README 与 [api/README.md](../README.md) 的相关说明。

## 验证

```bash
cd api
python -m pytest -q
```
