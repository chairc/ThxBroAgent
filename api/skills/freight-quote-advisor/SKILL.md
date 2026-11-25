---
name: freight-quote-advisor
description: 货代方案与费用测算：按货物参数推荐FCL/LCL/空运/铁路，输出计费重、费用明细与关税估算。
keywords: [货代报价, 海运费估算, 整箱还是拼箱, 体积重, 计费重, 进口关税, 报关单证, FCL, LCL]
category: logistics
version: 1.0.1
enabled: true
---

# 货代方案与费用测算顾问

把"这票货怎么走、要花多少钱、要哪些单证、有什么坑"变成一次可复现的计算，而不是凭经验拍脑袋。

## 一、何时使用

出现以下任一说法就调用本技能：
- "帮我算一下这票货走什么方式、多少钱"
- "18.5 方 3.2 吨到洛杉矶，走整箱还是拼箱"
- "报个价 / 估算海运费 / 费用明细拆一下"
- "体积重怎么算 / 计费重是多少"
- "到美国要哪些单证 / AMS ISF 要不要做"
- "这个 HS 编码关税大概多少"
- "有什么风险要注意"（结合货物属性与目的国）

## 二、快速开始（3 步）

1. **收集信息**：向用户确认货物（品名、HS 编码、件数、实重 kg、体积 CBM、货值 USD、是否危险品/带电池/木质包装）与路线（起运地、目的地、贸易术语、偏好方式）。
2. **跑测算**：把信息写成 JSON，调用脚本。
   ```bash
   python scripts/quote_calculator.py --input request.json --format md
   ```
3. **解读输出**：用 `references/` 里的知识库解释结果（术语含义、为什么这么选、风险怎么防），并提示费用为估算值、以实际合约价为准。

## 三、输入契约（request.json）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `cargo.name` | string | 否 | 品名，仅用于展示 |
| `cargo.hs_code` | string | 否 | HS 编码，用于匹配关税示例税率 |
| `cargo.quantity` | int | 否 | 件数 |
| `cargo.gross_weight_kg` | number | **是** | 总毛重（kg） |
| `cargo.volume_cbm` | number | **是** | 总体积（立方米） |
| `cargo.declared_value_usd` | number | **是** | 申报货值（USD） |
| `cargo.is_dangerous` | bool | 否 | 是否危险品，触发 MSDS/危包证 |
| `cargo.has_battery` | bool | 否 | 是否带电池，触发 UN38.3 |
| `cargo.wooden_packaging` | bool | 否 | 木质包装，触发熏蒸/IPPC |
| `route.origin` | string | 否 | 起运地 |
| `route.destination` | string | **是** | 目的地（用于匹配区域时效与国别规则） |
| `route.incoterm` | string | 否 | EXW/FCA/FOB/CIF/DAP/DDP 等，影响完税价与风险 |
| `route.preferred_mode` | string | 否 | `auto`/`sea`/`air`/`rail`，默认 auto |
| `options.insurance` | bool | 否 | 是否投保（按货值比例计费） |
| `options.pickup` | bool | 否 | 是否上门提货 |
| `options.certificate_of_origin` | bool | 否 | 是否办原产地证 |
| `options.destination_delivery` | bool | 否 | 是否含尾程派送 |

最小可运行输入：`cargo.gross_weight_kg`、`cargo.volume_cbm`、`cargo.declared_value_usd`、`route.destination`。

## 四、输出契约

`--format json` 返回结构化结果：

| 字段 | 内容 |
|---|---|
| `ok` / `summary` | 是否成功；一句话结论 |
| `recommendation` | `mode`(sea/air/rail)、`service`(FCL/LCL/AIR/RAIL)、`container_type`、`container_count`、`reason` |
| `chargeable_weight` | 实重、体积重、**计费重**及取大依据 |
| `cost.items` | 逐项费用（含分组 freight/surcharge/origin/optional/destination） |
| `cost.total_usd` | 总费用；另有 `unit_cost_per_cbm_usd`/`unit_cost_per_kg_usd` |
| `duty_estimate` | HS 前缀、完税价、关税率/额、增值税、税费合计 |
| `documents_required` | 按货物属性与目的国动态生成的单证清单 |
| `risk_alerts` | `level`(high/mid/low) + 风险 + 应对动作 |
| `transit` | 区域、干线时效、含缓冲天数 |
| `disclaimer` | 免责说明 |

`--format md` 返回可直接发给客户/同事的中文报告（7 个章节表格）。

## 五、参数配置（config.json）

**全部可调，改配置即改结果，不用改代码。** 主要分组：

| 分组 | 关键参数 | 作用 |
|---|---|---|
| `currency` | `rates_to_base` | 汇率换算（CNY/EUR → USD） |
| `volumetric` | `air_divisor_cm3_per_kg`、`sea_lcl_kg_per_cbm` | 体积重换算系数 |
| `containers` | 各柜型 `cbm`/`max_kg` | 柜型容量与限重 |
| `fcl_threshold_cbm` / `load_factor` | 15.0 / 0.9 | 整箱判定阈值与装柜率 |
| `air_prefer` | `max_chargeable_kg`、`min_value_density_usd_per_kg` | 空运推荐条件 |
| `ocean_base_usd` / `lcl_rate_usd_per_rt` / `air_rate_usd_per_kg` / `rail_rate_usd_per_kg` | 各方式基础运价 | **核心，须替换为真实合约价** |
| `surcharge_pct_of_base` / `surcharge_flat_usd_per_box` | BAF/CAF/PSS/PCS | 附加费 |
| `origin_charges_cny` | THC/DOC/订舱/报关/拖车/CFS | 起运港本地费 |
| `destination_charges_usd` | DTHC/D-O/清关/尾程 | 目的港费用 |
| `country_rules` | 各国 `manifest`、`manifest_fee_usd`、`note` | 美线 AMS/ISF、欧线 ENS、墨西哥 RFC/NOM |
| `hs_duty` | 按 HS 前缀的 `duty_rate`/`vat_rate` | 关税示例税率 |
| `regions` | 各区域 `sea_days`/`air_days`/`rail_days` | 时效 |
| `risk_thresholds` | 低值/重货/装柜余量阈值 | 风险触发线 |

## 六、工作流（Agent 执行规范）

1. 信息不全时**只追问缺失的必填字段**，不要一次问一堆。
2. 写 `request.json` → 跑脚本 → 读 JSON 结果。
3. 用 `references/` 知识库解释结论：
   - 术语看不懂 → `01-basic-concepts.md`
   - 讲流程/时间节点 → `02-business-flow.md`
   - 贸易术语责任划分 → `03-incoterms.md`
   - 单证/报关/HS → `04-documents-customs.md`
   - 费用项含义/避坑 → `05-cost-structure.md`
   - 异常处置 → `06-exceptions.md`
   - 常见疑问 → `07-faq.md`
4. **必须声明**：结果基于 config.json 示例费率，属估算，实际以承运人报价与合同为准。

## 七、使用示例

**示例 1：整箱海运到美西**（脚本内置，`--example` 可复现）
```bash
python scripts/quote_calculator.py --example --format md
```
输入 18.5 CBM / 3200 kg / $45000 / 针织服装(6109.10) → 洛杉矶 / FOB / auto
输出：推荐 **海运 FCL 20GP × 1**，计费重 3700 kg，总费用约 $3475.52，时效约 21 天，单证含 AMS/ISF，风险含无单放货提示。

**示例 2：泡货空运**
```bash
echo '{"cargo":{"volume_cbm":3.0,"gross_weight_kg":100,"declared_value_usd":30000,"hs_code":"8517.62"},
"route":{"destination":"Los Angeles","incoterm":"DDP","preferred_mode":"air"},
"options":{"insurance":true}}' | python scripts/quote_calculator.py --format md
```
→ 体积重 500 kg 主导计费重，DDP 触发"卖方承担进口税费"高风险提示。

**示例 3：小货拼箱到欧洲**
```bash
echo '{"cargo":{"volume_cbm":5.0,"gross_weight_kg":900,"declared_value_usd":3000,"hs_code":"6109.10"},
"route":{"destination":"Rotterdam","incoterm":"FOB","preferred_mode":"sea"},
"options":{"destination_delivery":true}}' | python scripts/quote_calculator.py --format md
```
→ 推荐 LCL，触发 ENS 申报与拼箱混装风险提示。

## 八、边界（绝不做什么）

- 不把估算结果说成最终报价；不代替承运人/报关行的正式确认。
- 不伪造 HS 编码税率、认证资质（NOM/CE/FDA 等）；不确定时建议查官方或咨询持牌报关行。
- 不代为提交报关、订舱、付款等需要用户授权的实操作业。
- 涉及危险品/仿牌/违禁品，只做合规提示，不提供规避申报的方案。
- 不修改用户其他文件；只在会话内输出报告，写文件需用户确认。

## 九、脚本接口速查

```
python scripts/quote_calculator.py --input <文件> [--config <文件>] [--format json|md]
python scripts/quote_calculator.py --example            # 打印示例输入+输出
python scripts/quote_calculator.py --self-test          # 11 项内置自检
```
退出码：`0` 成功 / `1` 输入或配置错误 / `2` 自检失败。零第三方依赖，仅用标准库。
