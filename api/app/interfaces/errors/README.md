# interfaces/errors

全局异常处理器与统一错误响应。

## 目录结构

```text
errors/
├── __init__.py  # 包入口
└── exception_handlers.py  # 全局异常处理器。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `exception_handlers.py` | 全局异常处理器：映射应用层 `AppException`、领域层 `DomainError`、HTTP 异常与未捕获异常，并按请求语言渲染 `msg`。 |

## 依赖与边界

- 把各层异常映射为统一响应 `{code,msg,data}`；不得吞掉未知异常。
- 错误码与文案变更属于契约变更，必须同步前端与测试。
- 文案以英文为源（`app/core/i18n`），出口按 `X-Locale` / `Accept-Language` 渲染；`I18N_MODE` 缺省开启，显式 `off` 时恒为 legacy 中文、响应体与改动前逐字节一致。
- 带参数的动态文案用 `localized(英文模板, **参数)` 构造，出口按请求语言重新渲染。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[interfaces/README.md](../README.md)
