# api/tests/app/application

`test_knowledge_index.py` 用 pytest 验证向量输入、分块编辑与重排开关行为。

`test_project_assignment.py` 用 pytest 核对移动、重命名和删除只开启一个工作单元。

`test_schedule_reconcile.py` 覆盖双副本、重启、跨日、旧回调、漏跑与手动触发。

`test_schedule_reconcile.py` 覆盖清空和回读、无效输入保护旧值及正确 Cron 启用。

`test_execution_result.py` 验证等待、最终消息、失败、取消和租约释放。
