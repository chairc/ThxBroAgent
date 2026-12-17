# i18n（前端国际化）

源语言固定为 `en-US`（所有字典模板的基准），`zh-CN` 为译文。默认语言 `en-US`，可由管理端修改；
后端 `I18N_MODE` 缺省开启（语言切换入口在「外观设置」子菜单与登录页右上角）；显式 `off` 时前端强制 legacy 中文且不渲染入口，与改造前一致。

## 目录

| 文件 | 职责 |
|---|---|
| `index.ts` | 统一出口：导出语言常量、翻译/格式化函数、客户端语言辅助与 `I18nProvider` / `useI18n` |
| `config.ts` | 语言常量（`SUPPORTED_LOCALES` / `SOURCE_LOCALE` / `DEFAULT_LOCALE` / `LEGACY_LOCALE`）、Cookie 名与归一化 |
| `types.ts` | `MessageKey`（en-US 源字典键联合）、`Messages`、`MessageParams` |
| `translate.ts` | 插值、缺键回退英文源、告警去重；非组件代码用 `translate(locale, key, params)` |
| `format.ts` | `formatNumber`（`Intl`）；时长/相对时间/日期标签由字典模板渲染，保证 legacy 逐字节一致 |
| `client.ts` | 浏览器侧 Cookie 读写、`<html lang>` 同步、`resolveClientLocale()` |
| `server.ts` | 服务端 `getServerLocale()`：开关关闭 → legacy；否则 Cookie → `default_locale` → 出厂 `en-US` |
| `provider.tsx` | `I18nProvider` / `useI18n()`；切换语言写 Cookie、更新 `<html lang>`、`router.refresh()` |
| `messages/` | 按域拆分的双语字典，见 [messages/README.md](./messages/README.md) |

## 使用

```tsx
'use client'
import { useI18n } from '@/i18n/provider'

function Example() {
  const { t, locale, setLocale, enabled } = useI18n()
  return <button onClick={() => setLocale(locale === 'en-US' ? 'zh-CN' : 'en-US')}>{t('nav.newTask')}</button>
}
```

- 组件内只调用 `useI18n()`；`lib` 等非组件代码用 `translate()` + `resolveClientLocale()`。
- 新增文案先在 `messages/en-US` 写英文，再在 `messages/zh-CN` 补译文；`zh-CN` 用 `satisfies Messages`，
  缺键或多键在 `tsc --noEmit` 阶段报错。
- 禁止以文案文本做业务判定（错误分类看 `ApiError.code`）。
- 代码注释与日志不参与翻译。
- 语言偏好 Cookie：`NEXT_LOCALE`（1 年，`Path=/`，`SameSite=Lax`）；请求头由
  `lib/api/fetch.ts` 统一注入 `X-Locale` + `Accept-Language`。

## 测试

- `translate.test.ts`：插值、缺键回退与告警去重
- `parity.test.ts`：中英键集合一致
- `source.test.ts`：en-US 源字典无中文字符
- `server.test.ts` / `format.test.ts` / `provider.test.tsx`：服务端语言解析、数字格式化与 Provider 切换
- `components/toggles/locale-toggle.test.tsx` / `lib/api/fetch.i18n.test.ts`：语言切换入口与请求头注入
