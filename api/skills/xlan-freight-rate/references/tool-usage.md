# 海运运价查询接口说明

## 参数

`xlan_freight_rate`

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `origin_port` | string | 是 | — | 起运港：中文名、英文名或五字码，如 `宁波`、`Ningbo`、`CNNGB` |
| `destination_port` | string | 是 | — | 目的港：同上，如 `洛杉矶`、`Los Angeles`、`USLAX` |
| `carrier` | string | 否 | 空（不限船司） | 船公司名称或缩写，如 `MSK`、`马士基` |
| `date_range_start` | string，`YYYY-MM-DD` | 否 | 空（不限起始） | ETD 起始日期 |
| `date_range_end` | string，`YYYY-MM-DD` | 否 | 空（不限截止） | ETD 截止日期 |
| `lang` | string，`zh` 或 `en` | 否 | `zh` | 返回文案语言 |

上述工具名指远程服务内部的工具，不需要在WorkBuddy中另行注册。由 `scripts/query.py` 或 `scripts/query.mjs` 完成初始化和工具调用。省略的可选参数交由原服务处理；日期默认值为原说明，用户指定区间时应明确传入。

## 请求示例

```json
{
  "origin_port": "宁波",
  "destination_port": "洛杉矶",
  "lang": "zh"
}
```

相对日期始终按当前对话日期换算，不在技能中固定“今天”。

## 返回

远程服务一般返回摘要及Markdown表格，原结果字段为：ship_name、ship_voyage、voyage、vessel_parameter_name_cn、etd、eta、price_20、price_40、price_40h、currency_code、space、service_line_code。

客户端输出为JSON，主要字段：`ok`、`tool`、`result`、`content`、`structured_content`、`queried_at`。`result`为可直接用于业务回答的服务文本；`queried_at`是UTC调用时间。`content`和`structured_content`保留远程工具原始结果，便于检查来源。不要将调用时间误认为数据生效日期。

## 服务与兼容性

- 远程服务：https://erp.sea-win.com/hm/python/xlan/mcp/
- 协议：MCP Streamable HTTP，初始化协商版本 `2025-06-18`；支持JSON和SSE返回、会话标识、协议版本请求头以及会话关闭。
- 默认单次请求超时30秒，可用 `--timeout-ms` 调整；客户端有总等待上限。不会自动循环重试业务请求。
- `--health`确认本技能对应工具存在；`--help`和`--schema`不联网。
- Python版使用标准库，Node版使用内置fetch，无pip/npm依赖。两者只需选择一种。
- 默认无需认证，沿用原包的公开服务设置；若服务后续改变授权要求，按实际错误处理，不能认为安装技能即获得访问权限。
- 通常无需修改地址。服务迁移或本地测试可由维护者设置环境变量 `XLAN_MCP_URL`；远程地址要求HTTPS，HTTP仅允许本机回环测试。不要写入真实Token、Cookie或密码。
- 参数文件可包含UTF-8 BOM。客户端固定本技能的工具名称，拒绝未知字段，保留编码字符串和日期约束。

## 依据

- 用户提供的 `xlan-freight-rate.zip` 中的连接配置、技能说明与元信息。
- 2026年10月29日实际读取原服务的工具参数描述。
- WorkBuddy技能规范：https://open.workbuddy.cn/docs/skill
- WorkBuddy连接器规范：https://open.workbuddy.cn/docs/connector
