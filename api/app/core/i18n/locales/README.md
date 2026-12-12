# core/i18n/locales

语言词典数据。文件是纯数据，不含代码与密钥。

## 文件

| 文件 | 角色 |
| --- | --- |
| `zh-CN.json` | 中文词典：`source` 为「英文源模板 → 中文模板」。 |

源语言 `en-US` 的文案就是代码里的英文模板，不需要词典文件。

## 格式

```json
{
  "source": {
    "Session [{session_id}] not found": "会话[{session_id}]不存在"
  }
}
```

- 键必须与代码里的英文字面量**逐字节一致**（含标点与空格），否则视为缺词条并回落英文。
- 占位符名称在英文模板与译文模板中必须相同；缺失参数时渲染结果保留 `{name}` 原样，不抛异常。
- 同一英文模板只登记一次，多处复用。

## 新增词条

1. 代码里先写英文源模板。
2. 在 `zh-CN.json` 的 `source` 补中文模板，占位符同名。

## 新增语言

复制 `zh-CN.json` 结构为 `<locale>.json`，把值替换为该语言模板，并在 `app/core/i18n/locale.py` 的 `SUPPORTED_LOCALES` 与 `_LANGUAGE_PREFIX_MAP` 登记。

## 相关

- 上级结构：[core/i18n/README.md](../README.md)

`zh-CN.json` 补齐任务输入校验的中文翻译。
