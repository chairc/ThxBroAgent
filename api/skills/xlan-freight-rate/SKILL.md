---
name: xlan-freight-rate
description: 查询起运港到目的港的公开海运出口运价，可按船司与开船日期筛选。
keywords: [海运运价, 运价查询, 海运费, 船司, 开船日期, 箱型, 20GP, 40GP, 40HQ]
version: 1.1.0
enabled: true
---

# 海运运价查询

查询公开海运出口运价、海运报价、运费，比较同航线不同船司、船期或箱型价格时使用。历史周度走势应使用运价趋势技能。

## 执行查询

本技能包含可执行客户端，直接访问原连接器使用的公开只读服务。无需安装MCP连接器、启动本地MCP服务、配置Token或安装第三方包。需要联网，以及Python 3.8以上或Node.js 18以上的任意一种运行时。

1. 补齐必要参数；缺少港口或商品信息时先根据对话补齐，不能虚构。完整参数见 @references/tool-usage.md，也可运行脚本的 `--schema` 查看。
2. 定位本SKILL.md所在的技能目录，按该目录解析 `scripts/` 和 `templates/` 的路径，不假定用户当前工作目录。将实际查询参数写入UTF-8 JSON请求文件，文件路径含空格时加引号。`templates/request.json`只是格式示例，须替换为用户实际需求。
3. 选择当前环境已提供的运行时执行以下任一命令。优先使用Python 3；Windows可将 `python3` 改为 `python`。只有命令不存在或运行时版本不满足时，才切换另一种运行时。

```bash
python3 scripts/query.py --input-file request.json
```

```bash
node scripts/query.mjs --input-file request.json
```

4. 脚本stdout为JSON。`ok: true`时读取 `result`，保留服务原始的日期、币种、单位、说明和缺失值；空结果只能说明查询范围内未返回数据。`ok: false`时读取 `error.code` 和 `error.message`，不得补造查询结果。退出码0为完成，1为服务或协议错误，2为参数错误。
5. 用清晰的业务语言整理结果，说明实际查询条件与服务返回的限制。查询失败不能拿示例数据或历史回答代替实时结果。

## 业务要点

1. 起运港、目的港使用用户给出的中文名、英文名或五字码，保留原意，不猜测港口代码。船司不明确时省略 carrier。
2. 用户给出“下周”“本月”等日期时，按当前对话日期换算为 YYYY-MM-DD，再传起止日期。未给日期时可省略，查询服务当前有效报价。
3. 20GP、40GP、40HQ等箱型在返回结果中选取相应价格列，不增加服务不存在的 container_type 参数。
4. 回答保留币种、箱型、ETD和可用舱位等限制。缺失价格不能填成0；只在同币种、同箱型、费用口径可比时计算区间或排序。最快选项须有可比较的时效数据。

## 连接检查和错误处理

- 本地帮助与参数：`python3 scripts/query.py --help`、`python3 scripts/query.py --schema`，均不联网；Node版使用相同选项。
- 需要定位连接问题时运行 `python3 scripts/query.py --health`，它只握手并确认本技能工具可用，不查询业务数据。
- `INVALID_ARGUMENTS`：按错误信息修正参数。日期必须是真实的 `YYYY-MM-DD`，不能起始晚于截止。
- `AUTH_REQUIRED`：原公开服务返回未授权，请联系服务维护方确认权限；本包不包含账号或凭证，不要求用户在对话中提供密码。
- `TIMEOUT`、`NETWORK_ERROR`、`HTTP_ERROR`、`SESSION_EXPIRED` 或 `UPSTREAM_ERROR`：可按问题缩小范围或重新执行一次；仍失败则如实报告。不要通过反复切换Python和Node重复请求。
- 运行时不满足时说明需要可执行的Python 3.8以上或Node.js 18以上环境。技能ZIP不会自动安装运行时，不要声称是离线数据包。

接口和返回字段见 @references/tool-usage.md。所有调用均为查询；本技能固定调用 `xlan_freight_rate`，不能用它调用其他工具。
