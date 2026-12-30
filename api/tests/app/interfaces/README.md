# interfaces 测试

接口层测试：HTTP 端点契约、权限策略与执行器、中间件、请求上下文与 i18n。

## 目录内容

| 路径 | 覆盖内容 |
| --- | --- |
| `endpoints/` | 公开/管理端 HTTP 端点契约、权限覆盖与边界，见 [endpoints/README.md](./endpoints/README.md) |
| `schemas/test_message_event_model_fields.py` | 消息事件 Schema 字段契约 |
| `test_auth_middleware_i18n.py` / `test_exception_handlers_i18n.py` | 中间件与异常处理的请求语言渲染 |
| `test_a2a_error_i18n.py` | A2A 入站错误的 `message`/`hint` 按请求语言渲染（`I18N_MODE=off` 回退 legacy 中文） |
| `test_automation_execution_i18n.py` | 定时任务执行记录 `error` 按请求语言渲染，无错误时保持 `None` |
| `test_i18n_catalog_coverage.py` | 接口文案中英文案覆盖门禁 |
| `test_request_user_context.py` | 请求级用户上下文与权限快照解析 |

## 验证

```bash
cd api
python -m pytest tests/app/interfaces -q
```
