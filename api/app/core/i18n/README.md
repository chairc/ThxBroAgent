# core/i18n

面向用户的接口文案本地化基础设施：请求语言解析、英文源模板渲染与词典数据。

## 目录结构

```text
i18n/
├── __init__.py   # 对外统一出口（语言解析 / 英文源翻译 / 模板渲染 / 开关判定）
├── locale.py     # 受支持语言、源语言、默认语言、legacy 语言与请求语言解析
├── catalog.py    # 词典加载（只读缓存）、英文源精确匹配、占位符渲染
└── locales/      # 词典数据（英文模板 → 目标语言模板）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `locale.py` | `resolve_request_locale(x_locale, accept_language)`：开关开启时按 `X-Locale` > `Accept-Language`（q 权重）> 默认 `en-US` 解析；开关关闭时恒为 legacy `zh-CN`。`negotiate_locale` 为纯函数，便于单测。 |
| `catalog.py` | `translate_source(英文模板, locale, params)` 命中词典后渲染；源语言直接渲染英文模板；缺词条回落英文并告警（同词条一次）。`render_template` 为纯渲染函数。 |

## 使用约定

- 文案在代码里写成**英文源模板**（gettext msgid 风格），译文写在 `locales/<locale>.json` 的 `source` 中，键就是英文模板本身。
- 静态文案直接传英文；带参数的动态文案把模板与参数交给异常（`msg_source` + `params`），由统一出口按请求语言渲染。
- 成功响应的 `msg` 不翻译；代码注释、日志、Agent 产物不参与翻译。
- SSE 的事件内容不整体翻译，但失败事件（`ErrorEvent` 的 `error` / `user_message` / `hint`）按执行语言渲染。
- 开关为环境变量 `I18N_MODE`（缺省 `on`；显式 `off` 时输出与改动前逐字节一致），由 `app/core/features.py::is_i18n_enabled` 判定。

## 新增语言

1. 在 `locales/` 下新增 `<locale>.json`（`source` 的键与英文源模板逐字节一致）。
2. 在 `locale.py` 的 `SUPPORTED_LOCALES` 登记语言标记（缺少区域码时的主语言归属在 `_LANGUAGE_PREFIX_MAP` 补齐）。

## 验证

```bash
cd api
python -m pytest tests/app/core/test_i18n_locale.py tests/app/core/test_i18n_catalog.py -q
```

## 相关

- 上级结构：[core/README.md](../README.md)
