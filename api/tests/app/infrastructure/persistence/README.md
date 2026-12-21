# api/tests/app/infrastructure/persistence

持久化层测试：仓储实现、模型映射与 SQL 行为校验。

## 目录内容

| 路径 | 覆盖内容 |
| --- | --- |
| `test_execution_history.py` | 执行历史聚合筛选与原有精确筛选 |
| `test_ledger_window.py` | 隔离 SQL 验证 33 条与超过 60 条时的活跃窗口 |
| `test_session_branch_lineage.py` | 隔离 SQL 验证分支家族递归查询（分叉边 + Worker 派生边、用户边界、多层链） |
| `app_config/test_llm_model_repository.py` | `llm_models` 仓储读写与加密字段映射 |
| `drive/test_drive_models.py` / `test_drive_search_sql.py` | 文件库 ORM 模型与 FTS/权限递归 SQL |
| `identity/test_deleted_session_assets.py` | 注销清理：会话事件清理、共享引用与失败冷却 |
| `identity/test_third_party_models.py` | 第三方登录 ORM 模型映射与唯一约束 |
| `skills/test_skill_description_length.py` | 技能描述长度约束 |

## 验证方式

```bash
cd api
python -m pytest tests/app/infrastructure/persistence -q
```
