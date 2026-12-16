#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""quote_calculator.py —— 货代方案与费用测算（零第三方依赖，仅用标准库）。

输入：JSON（货物 + 路线 + 选项）
输出：JSON 或 Markdown（运输方案 / 计费重 / 费用明细 / 关税估算 / 单证清单 / 风险提示 / 时效）

用法：
    python quote_calculator.py --input request.json                 # 从文件读输入
    echo '{...}' | python quote_calculator.py --format md           # 从 stdin 读
    python quote_calculator.py --example                            # 打印完整示例（输入+输出）
    python quote_calculator.py --self-test                          # 自检

退出码：0 成功；1 输入/配置错误；2 自检失败。
"""

import argparse
import json
import math
import os
import sys

try:  # 避免 Windows 控制台 GBK 输出乱码
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(HERE, "..", "config.json")

EXAMPLE_REQUEST = {
    "cargo": {
        "name": "针织服装",
        "hs_code": "6109.10",
        "quantity": 500,
        "gross_weight_kg": 3200.0,
        "volume_cbm": 18.5,
        "declared_value_usd": 45000.0,
        "is_dangerous": False,
        "has_battery": False,
        "wooden_packaging": True,
    },
    "route": {
        "origin": "Shanghai",
        "destination": "Los Angeles",
        "incoterm": "FOB",
        "preferred_mode": "auto",
    },
    "options": {
        "insurance": True,
        "pickup": True,
        "certificate_of_origin": True,
        "destination_delivery": True,
    },
}


# ---------------------------------------------------------------- 基础工具

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def money(x):
    return round(float(x) + 0.0, 2)


def to_base(amount, ccy, cfg):
    """把 amount（ccy 币种）换算为配置里的基准币种"""
    rates = cfg["currency"]["rates_to_base"]
    return amount * rates.get(ccy, 1.0)


def match_keyword(text, rules, default_key):
    """按关键词匹配规则表（国家/地区/HS 前缀），返回命中的键"""
    low = (text or "").lower()
    best_key, best_len = None, 0
    for key, rule in rules.items():
        if key == "DEFAULT":
            continue
        for kw in rule.get("keywords", []):
            if kw.lower() in low and len(kw) > best_len:
                best_key, best_len = key, len(kw)
    return best_key or default_key


def match_hs(hs_code, cfg):
    """按 HS 编码最长前缀匹配税率"""
    table = {k: v for k, v in cfg["hs_duty"].items() if not k.startswith("_")}
    hs = "".join(ch for ch in (hs_code or "") if ch.isdigit())
    for length in range(len(hs), 0, -1):
        if hs[:length] in table:
            return hs[:length], table[hs[:length]]
    return "DEFAULT", table.get("DEFAULT", {"label": "一般货物", "duty_rate": 0.05, "vat_rate": 0.0})


def resolve_region(destination, cfg):
    regions = cfg["regions"]
    return match_keyword(destination, regions, "DEFAULT")


def resolve_country(destination, cfg):
    rules = cfg["country_rules"]
    return match_keyword(destination, rules, None)


# ---------------------------------------------------------------- 计费重

def volumetric_kg(mode, volume_cbm, cfg):
    """体积重（kg）。空运按 cm3/6000，海运/铁路按 kg/CBM"""
    vol = cfg["volumetric"]
    if mode == "air":
        return volume_cbm * 1000000.0 / vol["air_divisor_cm3_per_kg"]
    if mode == "rail":
        return volume_cbm * vol["rail_kg_per_cbm"]
    return volume_cbm * vol["sea_lcl_kg_per_cbm"]


def chargeable_weight(mode, gross_kg, volume_cbm, cfg):
    """计费重 = max(实重, 体积重)，返回明细"""
    vkg = volumetric_kg(mode, volume_cbm, cfg)
    chargeable = max(float(gross_kg), vkg)
    return {
        "mode": mode,
        "gross_weight_kg": money(gross_kg),
        "volumetric_weight_kg": money(vkg),
        "chargeable_weight_kg": money(chargeable),
        "basis": "实重 %.2f kg vs 体积重 %.2f kg，取大者" % (gross_kg, vkg),
    }


# ---------------------------------------------------------------- 方案推荐

def pick_container(volume_cbm, gross_kg, cfg):
    """按体积选最小可用柜型，超出最大柜则计算柜数"""
    containers = cfg["containers"]
    usable = cfg.get("load_factor", 0.9)
    need = volume_cbm / usable if usable else volume_cbm
    order = ["20GP", "40GP", "40HQ", "45HQ"]
    for ctype in order:
        cap = containers[ctype]["cbm"]
        if need <= cap:
            return ctype, 1
    largest = containers["45HQ"]
    count = int(math.ceil(need / largest["cbm"]))
    max_by_weight = int(math.ceil(gross_kg / largest["max_kg"])) if gross_kg else 1
    return "45HQ", max(count, max_by_weight)


def recommend_mode(cargo, route, cfg):
    """推荐运输方式：海运整箱 / 海运拼箱 / 空运 / 铁路"""
    volume_cbm = float(cargo.get("volume_cbm") or 0)
    gross_kg = float(cargo.get("gross_weight_kg") or 0)
    value = float(cargo.get("declared_value_usd") or 0)
    preferred = (route.get("preferred_mode") or "auto").lower()

    air_cw = chargeable_weight("air", gross_kg, volume_cbm, cfg)["chargeable_weight_kg"]
    density = (value / air_cw) if air_cw else 0.0
    ap = cfg["air_prefer"]
    prefer_air = (air_cw <= ap["max_chargeable_kg"]) and (density >= ap["min_value_density_usd_per_kg"])

    if preferred in ("sea", "ocean"):
        chosen = "sea"
    elif preferred == "air":
        chosen = "air"
    elif preferred == "rail":
        chosen = "rail"
    else:
        chosen = "air" if prefer_air else "sea"

    plan = {"mode": chosen, "reason": "", "container_type": None, "container_count": 0, "service": None}

    if chosen == "sea":
        if volume_cbm >= cfg["fcl_threshold_cbm"]:
            ctype, count = pick_container(volume_cbm, gross_kg, cfg)
            plan.update({"container_type": ctype, "container_count": count, "service": "FCL"})
            plan["reason"] = "体积 %.2f CBM 已达整箱阈值 %.1f CBM，选 %s × %d 整箱更划算" % (
                volume_cbm, cfg["fcl_threshold_cbm"], ctype, count)
        else:
            plan.update({"service": "LCL"})
            plan["reason"] = "体积 %.2f CBM 未达整箱阈值 %.1f CBM，走拼箱按计费重计费" % (
                volume_cbm, cfg["fcl_threshold_cbm"])
    elif chosen == "air":
        plan["service"] = "AIR"
        plan["reason"] = "计费重 %.1f kg 且货值密度 %.2f USD/kg，空运性价比更优" % (air_cw, density)
    else:
        plan["service"] = "RAIL"
        plan["reason"] = "铁路比海运快、比空运便宜，适合亚欧内陆点"
    return plan


# ---------------------------------------------------------------- 费用测算

def calc_cost(plan, cargo, route, options, cfg):
    """按方案计算全链路费用，返回明细列表与合计"""
    items = []
    volume_cbm = float(cargo.get("volume_cbm") or 0)
    gross_kg = float(cargo.get("gross_weight_kg") or 0)
    value = float(cargo.get("declared_value_usd") or 0)
    mode = plan["mode"]

    # 干线基础运费
    if mode == "sea":
        if plan["service"] == "FCL":
            base = cfg["ocean_base_usd"][plan["container_type"]] * plan["container_count"]
            items.append({"item": "海运费 O/F（%s × %d）" % (plan["container_type"], plan["container_count"]),
                           "amount_usd": money(base), "group": "freight"})
        else:
            cw = chargeable_weight("sea", gross_kg, volume_cbm, cfg)
            rt = max(volume_cbm, gross_kg / 1000.0)
            base = cfg["lcl_rate_usd_per_rt"] * rt
            items.append({"item": "海运费 LCL（%.2f RT × $%.0f/RT）" % (rt, cfg["lcl_rate_usd_per_rt"]),
                           "amount_usd": money(base), "group": "freight"})
            items.append({"item": "CFS 拼箱操作费", "amount_usd": money(to_base(
                cfg["origin_charges_cny"]["CFS_PER_CBM"] * volume_cbm, "CNY", cfg)), "group": "origin"})
    elif mode == "air":
        cw = chargeable_weight("air", gross_kg, volume_cbm, cfg)
        base = cfg["air_rate_usd_per_kg"] * cw["chargeable_weight_kg"]
        items.append({"item": "空运费（%.1f kg × $%.2f/kg）" % (
            cw["chargeable_weight_kg"], cfg["air_rate_usd_per_kg"]),
            "amount_usd": money(base), "group": "freight"})
    else:
        cw = chargeable_weight("rail", gross_kg, volume_cbm, cfg)
        base = cfg["rail_rate_usd_per_kg"] * cw["chargeable_weight_kg"]
        items.append({"item": "铁路运费（%.1f kg × $%.2f/kg）" % (
            cw["chargeable_weight_kg"], cfg["rail_rate_usd_per_kg"]),
            "amount_usd": money(base), "group": "freight"})

    # 附加费（按基础运费百分比）
    for name, pct in cfg["surcharge_pct_of_base"].items():
        items.append({"item": "%s（基础运费 %.0f%%）" % (name, pct * 100),
                      "amount_usd": money(base * pct), "group": "surcharge"})

    # 附加费（按箱/票固定）
    flat = cfg["surcharge_flat_usd_per_box"] if plan["service"] == "FCL" else cfg["surcharge_flat_usd_lcl"]
    mult = plan["container_count"] if plan["service"] == "FCL" else 1
    for name, amt in flat.items():
        items.append({"item": "%s%s" % (name, "（每箱）" if plan["service"] == "FCL" else ""),
                      "amount_usd": money(amt * mult), "group": "surcharge"})

    # 起运港本地费用（CNY → 基准币）
    oc = cfg["origin_charges_cny"]
    if mode == "sea" and plan["service"] == "FCL":
        thc = oc["THC_40HQ"] if plan["container_type"] in ("40HQ", "45HQ") else oc["THC_20GP"]
        items.append({"item": "THC 码头操作费", "amount_usd": money(to_base(thc * mult, "CNY", cfg)), "group": "origin"})
        items.append({"item": "拖车费", "amount_usd": money(to_base(oc["TRUCKING"] * mult, "CNY", cfg)), "group": "origin"})
        items.append({"item": "封条费", "amount_usd": money(to_base(oc["SEAL"] * mult, "CNY", cfg)), "group": "origin"})
    items.append({"item": "文件费 DOC", "amount_usd": money(to_base(oc["DOC"], "CNY", cfg)), "group": "origin"})
    items.append({"item": "订舱费", "amount_usd": money(to_base(oc["BOOKING"], "CNY", cfg)), "group": "origin"})
    items.append({"item": "出口报关费", "amount_usd": money(to_base(oc["CUSTOMS_EXPORT"], "CNY", cfg)), "group": "origin"})

    # 舱单申报费（按目的国规则）
    country = resolve_country(route.get("destination", ""), cfg)
    if country and mode == "sea":
        rule = cfg["country_rules"][country]
        if rule["manifest"] and rule["manifest_fee_usd"]:
            items.append({"item": "%s 舱单申报费" % "+".join(rule["manifest"]),
                          "amount_usd": money(rule["manifest_fee_usd"]), "group": "origin"})

    # 可选增值服务
    os_ = cfg["optional_services"]
    if options.get("insurance"):
        items.append({"item": "货运保险（货值 %.4f%%）" % (os_["insurance_rate_of_value"] * 100),
                      "amount_usd": money(value * os_["insurance_rate_of_value"]), "group": "optional"})
    if cargo.get("wooden_packaging"):
        items.append({"item": "木质包装熏蒸/IPPC", "amount_usd": money(to_base(os_["fumigation_cny"], "CNY", cfg)), "group": "optional"})
    if options.get("certificate_of_origin"):
        items.append({"item": "原产地证办理", "amount_usd": money(to_base(os_["certificate_of_origin_cny"], "CNY", cfg)), "group": "optional"})
    if options.get("pickup"):
        items.append({"item": "上门提货", "amount_usd": money(to_base(os_["pickup_cny"], "CNY", cfg)), "group": "optional"})

    # 目的港费用
    dc = cfg["destination_charges_usd"]
    if options.get("destination_delivery") or True:
        items.append({"item": "目的港 DTHC", "amount_usd": money(dc["DTHC"] * (mult if plan["service"] == "FCL" else 1)), "group": "destination"})
        items.append({"item": "换单费 D/O", "amount_usd": money(dc["DO_FEE"]), "group": "destination"})
        items.append({"item": "目的港清关费", "amount_usd": money(dc["CUSTOMS_CLEARANCE"]), "group": "destination"})
        if options.get("destination_delivery"):
            items.append({"item": "尾程派送（%.2f CBM）" % volume_cbm,
                          "amount_usd": money(dc["LAST_MILE_PER_CBM"] * volume_cbm), "group": "destination"})

    groups = {}
    for it in items:
        groups.setdefault(it["group"], 0.0)
        groups[it["group"]] += it["amount_usd"]
    total = sum(it["amount_usd"] for it in items)

    return {
        "items": items,
        "subtotals": {k: money(v) for k, v in groups.items()},
        "total_usd": money(total),
        "unit_cost_per_cbm_usd": money(total / volume_cbm) if volume_cbm else None,
        "unit_cost_per_kg_usd": money(total / gross_kg) if gross_kg else None,
    }


# ---------------------------------------------------------------- 关税估算

def calc_duty(cargo, route, cost_total_usd, cfg):
    """按 HS 前缀估算进口关税与增值税（示例税率）"""
    value = float(cargo.get("declared_value_usd") or 0)
    incoterm = (route.get("incoterm") or "").upper()
    hs_prefix, rule = match_hs(cargo.get("hs_code", ""), cfg)
    # C 组/D 组术语下完税价格含运费与保险
    customs_value = value + (cost_total_usd if incoterm in ("CIF", "CIP", "CFR", "CPT", "DAP", "DPU", "DDP") else 0.0)
    duty = customs_value * rule["duty_rate"]
    vat = (customs_value + duty) * rule["vat_rate"]
    return {
        "hs_prefix": hs_prefix,
        "hs_label": rule["label"],
        "incoterm": incoterm,
        "customs_value_usd": money(customs_value),
        "duty_rate": rule["duty_rate"],
        "duty_usd": money(duty),
        "vat_rate": rule["vat_rate"],
        "vat_usd": money(vat),
        "tax_total_usd": money(duty + vat),
        "note": "示例税率，仅供粗略估算；实际以目的国海关核定为准。",
    }


# ---------------------------------------------------------------- 单证与风险

def build_documents(cargo, route, plan, cfg):
    docs = ["商业发票 Commercial Invoice", "装箱单 Packing List", "贸易合同 Sales Contract",
            "报关单 Customs Declaration", "报关委托书（电子委托）"]
    if plan["mode"] == "sea":
        docs += ["海运提单 B/L" + ("（正本）" if plan["service"] == "FCL" else "（货代单 HBL）"),
                 "舱单 Manifest", "提货单 D/O（目的港换单用）"]
    elif plan["mode"] == "air":
        docs += ["空运单 AWB（非物权凭证）"]
    else:
        docs += ["铁路运单"]

    country = resolve_country(route.get("destination", ""), cfg)
    if country:
        rule = cfg["country_rules"][country]
        for m in rule.get("manifest", []):
            docs.append("%s 舱单申报" % m)
    if cargo.get("is_dangerous"):
        docs += ["MSDS 安全数据表", "危险包装证（危包证）", "危险品申报单"]
    if cargo.get("has_battery"):
        docs += ["电池 UN38.3 测试报告", "电池运输鉴定书"]
    if cargo.get("wooden_packaging"):
        docs.append("熏蒸证明 / IPPC 标识")
    if (route.get("incoterm") or "").upper() == "DDP":
        docs.append("进口国清关授权文件（DDP 由卖方承担清关）")
    return docs


def build_risks(cargo, route, plan, cfg):
    risks = []
    th = cfg["risk_thresholds"]
    gross_kg = float(cargo.get("gross_weight_kg") or 0)
    volume_cbm = float(cargo.get("volume_cbm") or 0)
    value = float(cargo.get("declared_value_usd") or 0)
    incoterm = (route.get("incoterm") or "").upper()

    if incoterm == "FOB":
        risks.append({"level": "high", "risk": "无单放货风险",
                      "action": "未收齐货款前谨慎电放；建议提单 Consignee 填 To Order 或指定货代目的港分公司控货。"})
    if incoterm == "DDP":
        risks.append({"level": "high", "risk": "卖方承担进口清关与全部税费",
                      "action": "务必核实目的国税率与合规资质，报价时预留税费波动空间。"})
    if incoterm == "EXW":
        risks.append({"level": "mid", "risk": "买方承担出口报关，易出现报关主体不清",
                      "action": "明确由谁办理出口报关与退税，避免买单出口。"})

    if gross_kg and value / max(gross_kg, 1) < th["low_value_density_usd_per_kg"]:
        risks.append({"level": "mid", "risk": "申报货值偏低，可能触发海关审价/布控查验",
                      "action": "按真实成交价申报，备好付汇凭证与原厂发票佐证。"})

    if cargo.get("is_dangerous"):
        risks.append({"level": "high", "risk": "危险品申报不实可致罚款、拒载甚至刑责",
                      "action": "提前提供 MSDS 与危包证，经承运人确认舱位后再订舱。"})
    if cargo.get("wooden_packaging"):
        risks.append({"level": "mid", "risk": "木质包装无 IPPC 标识会被检疫扣关",
                      "action": "出货前完成熏蒸并加施 IPPC 标识。"})

    if plan["service"] == "LCL":
        risks.append({"level": "low", "risk": "拼箱与其他货主混装，破损与延误风险略高",
                      "action": "要求货代做好分隔贴标，足额投保。"})
    if plan["service"] == "FCL" and plan["container_type"]:
        cap = cfg["containers"][plan["container_type"]]["cbm"] * cfg.get("load_factor", 0.9)
        if volume_cbm > cap - th["container_fill_alert_cbm_gap"]:
            risks.append({"level": "low", "risk": "货物体积接近柜型上限，可能装不下",
                          "action": "预留装柜余量或升级更大柜型，重新核算拖车与费用。"})
    if gross_kg and volume_cbm and gross_kg / volume_cbm > th["heavy_cargo_kg_per_cbm"]:
        risks.append({"level": "mid", "risk": "重货，可能触发超重附加费或超出柜型限重",
                      "action": "核对柜型 max_kg 限重，与承运人确认超重附加费。"})

    country = resolve_country(route.get("destination", ""), cfg)
    if country:
        note = cfg["country_rules"][country].get("note")
        if note:
            risks.append({"level": "mid", "risk": "目的国特殊合规要求（%s）" % country, "action": note})
    risks.append({"level": "low", "risk": "旺季可能甩柜/爆仓导致延误",
                  "action": "提前 2 周锁舱，要求书面舱位确认，约定甩柜赔偿条款。"})
    return risks


def build_transit(route, plan, cfg):
    region = resolve_region(route.get("destination", ""), cfg)
    r = cfg["regions"][region]
    key = {"sea": "sea_days", "air": "air_days", "rail": "rail_days"}[plan["mode"]]
    days = r.get(key)
    buffer_days = cfg["transit_buffer_days"]
    if days is None:
        return {"region": region, "mode": plan["mode"], "transit_days": None,
                "with_buffer_days": None,
                "note": "该目的地区域无%s时效数据，建议改选其他运输方式。" % plan["mode"]}
    return {"region": region, "mode": plan["mode"], "transit_days": days,
            "with_buffer_days": days + buffer_days,
            "note": "含 %d 天缓冲；不含清关与查验时间。" % buffer_days}


# ---------------------------------------------------------------- 主流程

def build_result(req, cfg):
    cargo = req.get("cargo") or {}
    route = req.get("route") or {}
    options = req.get("options") or {}

    for field in ("gross_weight_kg", "volume_cbm", "declared_value_usd"):
        if field not in cargo:
            raise ValueError("缺少必填字段 cargo.%s" % field)
    if not route.get("destination"):
        raise ValueError("缺少必填字段 route.destination")

    plan = recommend_mode(cargo, route, cfg)
    cw = chargeable_weight(plan["mode"], cargo["gross_weight_kg"], cargo["volume_cbm"], cfg)
    cost = calc_cost(plan, cargo, route, options, cfg)
    duty = calc_duty(cargo, route, cost["total_usd"], cfg)
    docs = build_documents(cargo, route, plan, cfg)
    risks = build_risks(cargo, route, plan, cfg)
    transit = build_transit(route, plan, cfg)

    return {
        "ok": True,
        "summary": "%s → %s，推荐 %s（%s），预估总费用 %s USD，时效约 %s 天" % (
            route.get("origin", "?"), route.get("destination", "?"),
            plan["mode"], plan["service"], cost["total_usd"], transit["with_buffer_days"]),
        "recommendation": plan,
        "chargeable_weight": cw,
        "cost": cost,
        "duty_estimate": duty,
        "documents_required": docs,
        "risk_alerts": risks,
        "transit": transit,
        "disclaimer": "费率与时效来自 config.json 教学示例，仅供估算，实际以承运人报价与合同为准。",
    }


def render_md(res):
    L = []
    L.append("## 货代方案与费用测算结果")
    L.append("")
    L.append("**%s**" % res["summary"])
    L.append("")
    p = res["recommendation"]
    L.append("### 1. 推荐方案")
    L.append("- 运输方式：**%s（%s）**" % (p["mode"], p["service"]))
    if p["container_type"]:
        L.append("- 柜型/数量：%s × %d" % (p["container_type"], p["container_count"]))
    L.append("- 依据：%s" % p["reason"])
    L.append("")
    c = res["chargeable_weight"]
    L.append("### 2. 计费重")
    L.append("| 项目 | 数值 |")
    L.append("|---|---|")
    L.append("| 实重 | %.2f kg |" % c["gross_weight_kg"])
    L.append("| 体积重 | %.2f kg |" % c["volumetric_weight_kg"])
    L.append("| **计费重** | **%.2f kg** |" % c["chargeable_weight_kg"])
    L.append("")
    L.append("> %s" % c["basis"])
    L.append("")
    L.append("### 3. 费用明细（%s）" % res["cost"]["total_usd"])
    L.append("| 费用项 | 金额(USD) |")
    L.append("|---|---|")
    for it in res["cost"]["items"]:
        L.append("| %s | %.2f |" % (it["item"], it["amount_usd"]))
    L.append("| **合计** | **%.2f** |" % res["cost"]["total_usd"])
    L.append("")
    d = res["duty_estimate"]
    L.append("### 4. 关税估算（HS %s / %s）" % (d["hs_prefix"], d["hs_label"]))
    L.append("- 完税价格：%.2f USD（术语 %s）" % (d["customs_value_usd"], d["incoterm"]))
    L.append("- 关税（%.1f%%）：%.2f USD" % (d["duty_rate"] * 100, d["duty_usd"]))
    L.append("- 增值税（%.1f%%）：%.2f USD" % (d["vat_rate"] * 100, d["vat_usd"]))
    L.append("- **税费合计：%.2f USD**" % d["tax_total_usd"])
    L.append("")
    L.append("### 5. 单证清单")
    for i, doc in enumerate(res["documents_required"], 1):
        L.append("%d. %s" % (i, doc))
    L.append("")
    L.append("### 6. 风险提示")
    L.append("| 级别 | 风险 | 应对 |")
    L.append("|---|---|---|")
    for r in res["risk_alerts"]:
        L.append("| %s | %s | %s |" % (r["level"], r["risk"], r["action"]))
    L.append("")
    t = res["transit"]
    L.append("### 7. 时效")
    if t["transit_days"]:
        L.append("- 区域：%s，干线时效 %d 天，含缓冲 %d 天" % (t["region"], t["transit_days"], t["with_buffer_days"]))
    else:
        L.append("- %s" % t["note"])
    L.append("")
    L.append("> %s" % res["disclaimer"])
    return "\n".join(L)


def self_test(cfg):
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    # 1 整箱场景
    r1 = build_result(EXAMPLE_REQUEST, cfg)
    check("整箱推荐命中 FCL", r1["recommendation"]["service"] == "FCL")
    check("费用总额为正", r1["cost"]["total_usd"] > 0)
    check("计费重不小于实重", r1["chargeable_weight"]["chargeable_weight_kg"] >= 3200)

    # 2 泡货空运（体积重主导）
    air_req = json.loads(json.dumps(EXAMPLE_REQUEST))
    air_req["route"]["preferred_mode"] = "air"
    air_req["cargo"]["volume_cbm"] = 3.0
    air_req["cargo"]["gross_weight_kg"] = 100.0
    air_req["cargo"]["declared_value_usd"] = 30000.0
    r2 = build_result(air_req, cfg)
    check("空运体积重=500kg（3CBM/6000）", abs(r2["chargeable_weight"]["volumetric_weight_kg"] - 500.0) < 1.0)
    check("泡货计费重取体积重", r2["chargeable_weight"]["chargeable_weight_kg"] == 500.0)

    # 3 小货拼箱
    lcl_req = json.loads(json.dumps(EXAMPLE_REQUEST))
    lcl_req["route"]["preferred_mode"] = "sea"
    lcl_req["cargo"]["volume_cbm"] = 5.0
    lcl_req["cargo"]["gross_weight_kg"] = 900.0
    lcl_req["cargo"]["declared_value_usd"] = 3000.0
    r3 = build_result(lcl_req, cfg)
    check("小体积走拼箱", r3["recommendation"]["service"] == "LCL")

    # 4 危险品/木质包装触发附加单证
    dg_req = json.loads(json.dumps(EXAMPLE_REQUEST))
    dg_req["cargo"]["is_dangerous"] = True
    dg_req["cargo"]["wooden_packaging"] = True
    r4 = build_result(dg_req, cfg)
    check("危险品触发 MSDS", any("MSDS" in d for d in r4["documents_required"]))
    check("危险品触发风险提示", any(r["risk"].find("危险品") >= 0 for r in r4["risk_alerts"]))

    # 5 美国航线触发 AMS/ISF
    r5 = build_result(EXAMPLE_REQUEST, cfg)
    check("美线触发 AMS 申报", any("AMS" in d for d in r5["documents_required"]))

    # 6 FOB 触发无单放货提示
    check("FOB 触发无单放货提示", any(r["risk"].find("无单放货") >= 0 for r in r5["risk_alerts"]))

    # 7 缺字段应报错
    try:
        build_result({"cargo": {}, "route": {}}, cfg)
        check("缺字段时抛错", False)
    except ValueError:
        check("缺字段时抛错", True)

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print("%s %s" % ("PASS" if ok else "FAIL", n))
    print("\n自检：%d/%d 通过" % (len(checks) - len(failed), len(checks)))
    return 0 if not failed else 2


def main():
    ap = argparse.ArgumentParser(description="货代方案与费用测算（零依赖）")
    ap.add_argument("--input", "-i", help="输入 JSON 文件路径；省略则从 stdin 读取")
    ap.add_argument("--config", "-c", default=DEFAULT_CONFIG, help="参数配置文件路径（默认 ../config.json）")
    ap.add_argument("--format", "-f", choices=["json", "md"], default="json", help="输出格式")
    ap.add_argument("--example", action="store_true", help="打印完整示例（输入 + 输出）")
    ap.add_argument("--self-test", action="store_true", help="运行内置自检")
    args = ap.parse_args()

    try:
        cfg = load_json(os.path.abspath(args.config))
    except Exception as e:
        print("读取配置失败: %s" % e, file=sys.stderr)
        return 1

    if args.self_test:
        return self_test(cfg)

    if args.example:
        res = build_result(EXAMPLE_REQUEST, cfg)
        print("===== 示例输入 (request.json) =====")
        print(json.dumps(EXAMPLE_REQUEST, ensure_ascii=False, indent=2))
        print("\n===== 示例输出 (%s) =====" % args.format)
        print(render_md(res) if args.format == "md" else json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    try:
        if args.input:
            req = load_json(args.input)
        else:
            req = json.loads(sys.stdin.read() or "{}")
    except Exception as e:
        print("读取输入失败: %s" % e, file=sys.stderr)
        return 1

    try:
        res = build_result(req, cfg)
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False, indent=2))
        return 1

    print(render_md(res) if args.format == "md" else json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
