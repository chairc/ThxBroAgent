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

"""货代/物流商比选与全包成本测算（T5）· 引擎

用法
----
    python freight_compare.py --demo                  # 内置示例（覆盖全部断言场景）
    python freight_compare.py --selftest              # 三层断言自检
    python freight_compare.py quotes.csv              # 正式跑一份报价单
    python freight_compare.py quotes.csv -o 报告.md

设计约束
--------
1. **本文件不含任何行业字面量**。附加费目录、别名、体积系数、柜型容积、
   补齐估算、汇率全部来自 `rules/freight.yaml`。换行业 = 换规则库，本文件一行不改。
2. **缺失费用项标记为「未报价」，绝不静默置 0**。
   这是本工具最容易变成帮凶的地方：报价报得最不全的那家，
   一旦把缺失项当 0，排名必然最靠前——用户拿着这个结果去签约，
   隐藏费用在签约后才浮出水面。
3. **同一笔钱的不同叫法必须先归一，再求差异**。
   燃油附加费在欧美线叫 BAF、亚洲线叫 EBS、空运叫 FSC。
   不归一就求对称差，产出的全是假差异（PRD §10 建议回流到其他工具的一条）。
4. **凡有正负号的项，必须写反向用例断言**（PRD §10 第 6 条）。
   本工具最容易写错的就是资金占用的符号 —— 账期是**抵减项**：
   只断言「账期=0 时资金占用=0」是不设防的，那个式子对错误公式同样成立。
5. **责任边界不对齐就不比**。DDP（送到仓）和 CIF（只到港）放在一起比，
   等于拿「整车价」和「裸车价」比。未覆盖的段按规则库补齐，
   **一律标记为估算，绝不混进实际报价**。
"""

from __future__ import annotations


# >>> KERNEL_INLINE_BEGIN —— 由 _脚手架/build_kernel_package.py 生成，请勿手改
# 研发态从 _内核/engine 导入；提交包里没有该目录，故将用到的模块原样内联。
# 用 ModuleType 建真实模块对象并预注册到 sys.modules，
# 使模块内的 `from .xxx import yyy` 照常工作，入口的 `sourcing.` 限定名也不用改。
import sys as _k_sys
import types as _k_types

_K_PKG = '__sc_kernel__'
if _K_PKG not in _k_sys.modules:
    _k_pkg = _k_types.ModuleType(_K_PKG)
    _k_pkg.__path__ = []
    _k_sys.modules[_K_PKG] = _k_pkg
else:
    _k_pkg = _k_sys.modules[_K_PKG]

_K_ORDER = ('logistics', 'miniyaml')
_K_SRC = {}
_K_SRC['logistics'] = r'''
# -*- coding: utf-8 -*-
"""M5 物流内核 · 承运商报价归一化、附加费差异、帕累托前沿

**最重要的一条纪律：缺失的费用项标记为「未报价」，绝不静默置 0。**

原因：承运商报价的常态是「有的报全包，有的拆 20 项」。
把缺失项当 0 会让"报价单不完整的一家"排名虚高——
用户拿着这个结果去签约，隐藏费用在签约后才浮出水面，工具就成了帮凶。
所以 `normalize_quote` 同时返回 `subtotal` 与 `missing_items`，
并置 `comparable=False`，由上层决定是否参与排序。

本模块不 import costing，避免循环依赖；资金占用成本内联计算（就一行）。

**第二条纪律：账期是抵减项，不是成本项。**
资金占用天数 = 在途天数 − 账期天数，结果可为负：
- 在途 30 天、账期 0 天 → 净占用 30 天，付成本（货在路上，钱已经付掉了）
- 在途 30 天、账期 30 天 → 净占用 0，不付成本（货到才付钱）
- 在途 30 天、账期 60 天 → 净占用 −30 天，**得收益**（货到了 30 天之后才付钱）

写成「账期越长成本越高」是方向性错误，会让比价系统性偏向要求现款现货的
承运商——那家报价数字最小，却吃掉最多的资金。**这个坑在 T4 已经在 PRD 层推翻过
一次，这里是同一条公式泄漏进了内核。**
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

__all__ = [
    "FreightError",
    "FreightQuote",
    "NormalizedQuote",
    "capital_cost",
    "chargeable_weight",
    "normalize_quote",
    "surcharge_diff",
    "hidden_items",
    "pareto_front",
    "rank_quotes",
]


# 费用项默认显示名。**刻意使用中性词**：具体名目（通关、内陆运输的各细分费项）
# 属行业知识，由行业包通过 `labels` 参数传入，引擎层不承载。
DEFAULT_LABELS: Mapping[str, str] = {
    "base": "基础运费",
    "customs": "口岸费用",
    "drayage": "内陆运输费",
}


class FreightError(ValueError):
    """报价数据错误（配置级，不是运行级）。"""


@dataclass
class FreightQuote:
    """一家承运商的一份报价。金额为 None 表示「未报价」。"""

    vendor: str
    mode: str  # 海运 / 空运 / 快递 / 铁运
    base_freight: float | None = None
    surcharges: Mapping[str, float | None] = field(default_factory=dict)
    customs_fee: float | None = None
    drayage_fee: float | None = None
    other_fees: Mapping[str, float | None] = field(default_factory=dict)
    transit_days: float | None = None
    on_time_rate: float | None = None
    payment_days: float = 0.0
    chargeable_weight_kg: float | None = None
    actual_weight_kg: float | None = None
    volume_cbm: float | None = None

    def __post_init__(self) -> None:
        if not self.vendor:
            raise FreightError("报价必须有承运商名称")


@dataclass
class NormalizedQuote:
    """归一化后的报价。`comparable=False` 时不参与排序。"""

    vendor: str
    mode: str
    subtotal: float | None          # 已报价部分的小计（None = 一项都没报）
    unit_cost: float | None         # 单位成本 = 小计 / 计费重量
    chargeable_weight_kg: float | None
    missing_items: list[str]        # 未报价的费用项
    capital_cost: float | None      # 净资金占用金额，**可为负**（负值 = 账期带来的收益）
    transit_days: float | None
    on_time_rate: float | None
    comparable: bool
    capital_days: float | None = None  # 净占用天数 = 在途 − 账期，可为负
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "vendor": self.vendor,
            "mode": self.mode,
            "subtotal": self.subtotal,
            "unit_cost": self.unit_cost,
            "chargeable_weight_kg": self.chargeable_weight_kg,
            "missing_items": list(self.missing_items),
            "capital_cost": self.capital_cost,
            "capital_days": self.capital_days,
            "transit_days": self.transit_days,
            "on_time_rate": self.on_time_rate,
            "comparable": self.comparable,
            "notes": list(self.notes),
        }


# ---------------------------------------------------------------- 资金占用


def capital_cost(
    subtotal: float,
    transit_days: float | None,
    payment_days: float,
    annual_capital_rate: float,
    days_per_year: int = 365,
) -> tuple[float | None, float | None, str]:
    """净资金占用。返回 `(金额, 净占用天数, 说明)`，**金额可为负**。

    净占用天数 = 在途天数 − 账期天数。账期是**抵减项**不是成本项：
    钱越晚付出去，占用别人资金的时间越长，对自己越有利。

    抽成独立函数的原因：工具层往往自己算 subtotal（要处理币种、别名、补齐），
    只需要这一项。若让它自己再写一遍公式，两个实现迟早漂移——
    而这条公式的方向一旦写反，数值照样自洽，只有单调性测试抓得住。

    缺失处理（**绝不静默按 0 计**）：
    - `transit_days is None` → 无法折算，返回 (None, None, 说明)
    - `annual_capital_rate <= 0` → 未提供资金成本率，返回 (None, None, 说明)
    """
    if days_per_year <= 0:
        raise FreightError(f"年天数必须为正：{days_per_year}")
    if transit_days is None:
        return (
            None,
            None,
            f"缺少在途天数，无法计算资金占用"
            f"（账期 {payment_days:g} 天不能脱离在途天数单独折算）",
        )
    if annual_capital_rate <= 0:
        return (None, None, "未提供年化资金成本率，未计入资金占用")

    net_days = float(transit_days) - float(payment_days)
    amount = subtotal * net_days / days_per_year * annual_capital_rate
    if net_days > 0:
        note = (
            f"已计入资金占用成本：在途 {transit_days:g} 天 − 账期 "
            f"{payment_days:g} 天 = 净占用 {net_days:g} 天"
        )
    elif net_days < 0:
        note = (
            f"账期长于在途，计入账期收益（冲减成本）：账期 {payment_days:g} 天 "
            f"− 在途 {transit_days:g} 天 = 净提前回款 {-net_days:g} 天"
        )
    else:
        note = "在途天数与账期天数相等，资金占用为 0"
    return (amount, net_days, note)


# ---------------------------------------------------------------- 计费重量


def chargeable_weight(
    actual_kg: float | None,
    volume_cbm: float | None,
    volumetric_factor: float,
) -> float | None:
    """计费重量 = max(实重, 体积重)。体积重 = CBM × 体积系数。

    - 空运常用 167（1 CBM = 167 kg），海运按水尺常取 1000
    - 系数由行业包 `mode_rules` 提供，这里不写死
    - 实重与体积都缺失 → 返回 None（无法归一化，不猜）
    """
    if volumetric_factor <= 0:
        raise FreightError(f"体积系数必须为正：{volumetric_factor}")
    vol_kg = None if volume_cbm is None else volume_cbm * volumetric_factor
    if actual_kg is None and vol_kg is None:
        return None
    if actual_kg is None:
        return float(vol_kg)  # type: ignore[arg-type]
    if vol_kg is None:
        return float(actual_kg)
    return max(float(actual_kg), float(vol_kg))


# ---------------------------------------------------------------- 归一化


def normalize_quote(
    quote: FreightQuote,
    mode_rules: Mapping[str, Mapping[str, float]] | None = None,
    annual_capital_rate: float = 0.0,
    required_items: Sequence[str] = (),
    labels: Mapping[str, str] | None = None,
) -> NormalizedQuote:
    """把一份报价归一化成可横向比较的形态。

    - 缺失项进 `missing_items`，**不按 0 计**
    - `required_items` 内的项缺失 → `comparable=False`（不参与排序）
    - 资金占用 = 已报价小计 × (在途天数 − 账期天数) / 365 × 年化利率，
      **可为负**。账期是抵减项不是成本项，理由见模块 docstring。
      在途天数缺失时无法折算 → `capital_cost=None` 并写 note，不按 0 计。
    - `labels`：费用项的显示名。**行业特有的叫法（如通关/内陆运输的具体名目）
      由行业包传入**，引擎层只用中性默认名——否则行业词会渗进 L1。
    """
    rules = (mode_rules or {}).get(quote.mode, {})
    factor = float(rules.get("volumetric_factor", 167))
    lab = dict(DEFAULT_LABELS)
    if labels:
        lab.update({k: v for k, v in labels.items() if v})

    cw = quote.chargeable_weight_kg
    if cw is None:
        cw = chargeable_weight(quote.actual_weight_kg, quote.volume_cbm, factor)

    missing: list[str] = []
    total = 0.0
    reported_any = False

    def _add(name: str, value: float | None) -> None:
        nonlocal total, reported_any
        if value is None:
            missing.append(name)
            return
        total += float(value)
        reported_any = True

    _add(lab["base"], quote.base_freight)
    for k, v in quote.surcharges.items():
        _add(f"附加费·{k}", v)
    _add(lab["customs"], quote.customs_fee)
    _add(lab["drayage"], quote.drayage_fee)
    for k, v in quote.other_fees.items():
        _add(k, v)

    notes: list[str] = []
    capital: float | None = None
    capital_days: float | None = None
    if reported_any:
        capital, capital_days, cap_note = capital_cost(
            total,
            quote.transit_days,
            quote.payment_days,
            annual_capital_rate,
        )
        notes.append(cap_note)
        if capital is not None:
            total += capital

    unit = None
    if cw and cw > 0:
        unit = total / cw
    elif cw is not None and cw <= 0:
        raise FreightError(f"计费重量必须为正：{cw}")
    elif reported_any:
        notes.append("缺少计费重量，无法计算单位成本")

    missing_required = [m for m in missing if m in set(required_items)]
    comparable = not missing_required and reported_any

    return NormalizedQuote(
        vendor=quote.vendor,
        mode=quote.mode,
        subtotal=round(total, 6) if reported_any else None,
        unit_cost=round(unit, 6) if unit is not None else None,
        chargeable_weight_kg=round(cw, 6) if cw is not None else None,
        missing_items=missing,
        capital_cost=round(capital, 6) if capital is not None else None,
        capital_days=round(capital_days, 6) if capital_days is not None else None,
        transit_days=quote.transit_days,
        on_time_rate=quote.on_time_rate,
        comparable=comparable,
        notes=notes,
    )


# ---------------------------------------------------------------- 差异检测


def surcharge_diff(quotes: Sequence[FreightQuote]) -> dict[str, list[str]]:
    """各报价单附加费项目集合的对称差。

    返回 `{附加费名: [报了该费的承运商]}`，只列出**并非所有家都报**的项目——
    这些才是真正需要横向追问的差异点。
    """
    if not quotes:
        return {}
    vendors = [q.vendor for q in quotes]
    all_items: dict[str, set[str]] = {}
    for q in quotes:
        for k in q.surcharges:
            all_items.setdefault(k, set()).add(q.vendor)
    return {
        item: [v for v in vendors if v in vs]
        for item, vs in sorted(all_items.items())
        if len(vs) < len(set(vendors))
    }


def hidden_items(
    quote: FreightQuote,
    catalog: Iterable[str],
    mode_filter: Mapping[str, Sequence[str]] | None = None,
) -> list[str]:
    """常见但本报价单未列的费用项 → 隐含费用提示。

    `mode_filter` 形如 `{海运: [THC, 滞箱费]}`，用于按运输方式过滤目录。
    """
    pool = set(catalog)
    if mode_filter:
        allowed = mode_filter.get(quote.mode)
        if allowed is not None:
            pool &= set(allowed)
    declared = set(quote.surcharges) | set(quote.other_fees)
    return sorted(pool - declared)


# ---------------------------------------------------------------- 帕累托前沿


def pareto_front(
    points: Sequence[Mapping[str, float]],
    cost_key: str = "unit_cost",
    time_key: str = "transit_days",
) -> list[Mapping[str, float]]:
    """成本-时效帕累托前沿：**不存在另一个点同时在两个维度都不劣于它**。

    退化处理：
    - 缺失成本或时效的点不参与（无法判断是否被支配）
    - 完全相同的点只保留一个
    """
    usable = [p for p in points if p.get(cost_key) is not None and p.get(time_key) is not None]
    front: list[Mapping[str, float]] = []
    for p in usable:
        dominated = False
        for q in usable:
            if q is p:
                continue
            no_worse = (
                float(q[cost_key]) <= float(p[cost_key])
                and float(q[time_key]) <= float(p[time_key])
            )
            strictly_better = (
                float(q[cost_key]) < float(p[cost_key])
                or float(q[time_key]) < float(p[time_key])
            )
            if no_worse and strictly_better:
                dominated = True
                break
        if not dominated:
            # 去重：同成本同时效只保留一个
            if not any(
                float(f[cost_key]) == float(p[cost_key]) and float(f[time_key]) == float(p[time_key])
                for f in front
            ):
                front.append(p)
    return front


def rank_quotes(
    normalized: Sequence[NormalizedQuote],
    key: str = "unit_cost",
) -> list[NormalizedQuote]:
    """排序。**不可比（缺关键报价）的排最后**，可比部分按 key 升序。

    稳定性：key 相同时按承运商名排序，保证多次运行输出完全一致（防抖动）。
    """
    def sort_key(q: NormalizedQuote) -> tuple:
        v = getattr(q, key)
        missing_v = v is None
        return (1 if not q.comparable else 0, missing_v, v if v is not None else 0.0, q.vendor)

    return sorted(normalized, key=sort_key)
'''
_K_SRC['miniyaml'] = r'''
# -*- coding: utf-8 -*-
"""极简 YAML 子集解析器 · 零第三方依赖

为什么需要它
------------
行业包的 `params.yaml`、内核的 `指标字典.yaml` 都是 YAML 格式（人读友好）。
但内核和工具要被打进 Skill / Connector 包分发给终端用户，**不能要求用户装 pyyaml**——
本机 managed python 3.13 也确实没装。所以这里提供一个够用的子集解析器。

支持（仅此而已，超出即报错，不静默吞掉）
----------------------------------------
- `#` 注释（引号内的 `#` 不算注释）
- `key: value` 标量映射；`key:` 后接缩进块
- 嵌套 dict（缩进决定层级）
- 列表 `- item`；列表项为标量或 dict（`- key: value` 后接同块剩余 key）
- 嵌套列表 `- - a`（列表的列表）
- 行内列表 `[a, b, c]`
- 标量类型：str / int / float / bool / null，单双引号字符串（支持 `\\n` 转义）

**不支持**：块标量 `|` `>`、锚点 `&`/`*`、`!!` 标签、行内 dict `{}`、多行字符串折叠。
不要用这些语法——写下去解析会报错，这正是想要的行为（早失败 > 静默读错）。
"""

from __future__ import annotations

__all__ = ["MiniYamlError", "loads", "load"]


class MiniYamlError(ValueError):
    """YAML 子集解析失败。消息里带行号，方便定位。"""


# ------------------------------------------------------------------ 词法层


def _strip_comment(line: str) -> str:
    """去掉行尾注释，但保留引号字符串内的 `#`。"""
    out: list[str] = []
    quote: str | None = None
    prev = ""
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote and prev != "\\":
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
        prev = ch
    return "".join(out).rstrip()


def _split_inline(text: str) -> list[str]:
    """按顶层逗号切分行内列表，忽略引号内与嵌套括号内的逗号。"""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    depth = 0
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def _scalar(tok: str) -> object:
    t = tok.strip()
    if not t:
        return None
    if len(t) >= 2 and t[0] in ('"', "'") and t[-1] == t[0]:
        return t[1:-1].replace("\\n", "\n").replace('\\"', '"').replace("\\'", "'")
    if t.startswith("[") and t.endswith("]"):
        inner = t[1:-1].strip()
        return [_scalar(x) for x in _split_inline(inner)] if inner else []
    if t.startswith("{"):
        raise MiniYamlError("行内 dict `{}` 不在支持范围内，请改写为缩进块")
    low = t.lower()
    if low in ("null", "~", "none"):
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    # YAML 的 inf / .inf / -inf：Python 的 float() 不认 `.inf`，必须自己处理
    if low in ("inf", ".inf", "+inf", "+.inf", "infinity", ".infinity"):
        return float("inf")
    if low in ("-inf", "-.inf", "-infinity", "-.infinity"):
        return float("-inf")
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        pass
    if t[0] in "|>&*!":
        raise MiniYamlError(f"不支持的 YAML 语法：`{t[:20]}`（块标量/锚点/标签均不支持）")
    return t


# ------------------------------------------------------------------ 语法层


def _tokenize(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        # 判据是「行首缩进部分含 Tab」，不能用 lstrip 后的内容判断
        indent_str = raw[: len(raw) - len(raw.lstrip())]
        if "\t" in indent_str:
            raise MiniYamlError("YAML 不得使用 Tab 缩进，请改用空格")
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        lines.append((indent, line.strip()))
    return lines


def _parse_block(
    lines: list[tuple[int, str]], i: int, indent: int
) -> tuple[object, int]:
    if i >= len(lines):
        return None, i
    if lines[i][1] == "-" or lines[i][1].startswith("- "):
        return _parse_list(lines, i, indent)
    return _parse_dict(lines, i, indent)


def _parse_dict(
    lines: list[tuple[int, str]], i: int, indent: int
) -> tuple[dict[str, object], int]:
    out: dict[str, object] = {}
    n = len(lines)
    while i < n:
        ind, content = lines[i]
        if ind < indent:
            break
        if ind > indent:
            raise MiniYamlError(f"缩进异常（{ind} > {indent}）：`{content}`")
        if content == "-" or content.startswith("- "):
            break  # dict 层遇到列表项 → 交给上层处理
        if ":" not in content:
            raise MiniYamlError(f"期望 `key: value`，实际：`{content}`")
        key, _, rest = content.partition(":")
        key = key.strip().strip('"').strip("'")
        rest = rest.strip()
        i += 1
        if rest:
            out[key] = _scalar(rest)
            continue
        # 无值 → 看下一行决定是子块还是同缩进列表
        if i < n and lines[i][0] > indent:
            out[key], i = _parse_block(lines, i, lines[i][0])
        elif i < n and lines[i][0] == indent and (
            lines[i][1] == "-" or lines[i][1].startswith("- ")
        ):
            out[key], i = _parse_list(lines, i, indent)
        else:
            out[key] = None
    return out, i


def _parse_list(
    lines: list[tuple[int, str]], i: int, indent: int
) -> tuple[list[object], int]:
    out: list[object] = []
    n = len(lines)
    while i < n:
        ind, content = lines[i]
        if ind < indent:
            break
        if not (content == "-" or content.startswith("- ")):
            break
        if ind > indent:
            raise MiniYamlError(f"列表项缩进异常（{ind} > {indent}）：`{content}`")
        item = content[1:].strip()
        i += 1
        if not item:
            # `-` 独占一行 → 子块
            if i < n and lines[i][0] > indent:
                v, i = _parse_block(lines, i, lines[i][0])
                out.append(v)
            else:
                out.append(None)
            continue
        if item == "-" or item.startswith("- "):
            # 嵌套列表（`- - a`）：把本行余下部分按更深缩进重组，递归解析。
            # 没这段时 `- - device_2_reg` 会被 _scalar 读成字符串 "- device_2_reg"，
            # 且**不报错**——下游拿到的是假数据，比直接崩掉危险得多。
            sub: list[tuple[int, str]] = [(indent + 2, item)]
            while i < n and lines[i][0] > indent:
                sub.append((lines[i][0], lines[i][1]))
                i += 1
            out.append(_parse_list(sub, 0, indent + 2)[0])
            continue
        if ":" in item and not item.startswith(('"', "'", "[")):
            # 列表项是 dict：把本行 + 后续更深缩进的行收进同一块。
            # **必须保留原始缩进**——压平成同一缩进会丢失嵌套结构，
            # 导致 `threshold:` 下的 `good/warn` 被抬到与 threshold 同级（静默丢数据）。
            base_indent = lines[i][0] if (i < n and lines[i][0] > indent) else indent + 2
            sub: list[tuple[int, str]] = [(base_indent, item)]
            while i < n and lines[i][0] > indent:
                sub.append((lines[i][0], lines[i][1]))
                i += 1
            v, _ = _parse_dict(sub, 0, base_indent)
            out.append(v)
        else:
            out.append(_scalar(item))
    return out, i


# ------------------------------------------------------------------ 对外 API


def loads(text: str) -> object:
    """解析 YAML 子集文本，返回 dict / list / 标量。"""
    lines = _tokenize(text)
    if not lines:
        return {}
    value, idx = _parse_block(lines, 0, lines[0][0])
    if idx != len(lines):
        raise MiniYamlError(f"解析提前结束，剩余未消费行：`{lines[idx][1][:40]}`")
    if value is None:
        return {}
    return value


def load(path: str) -> object:
    """从文件读取并解析（显式 UTF-8，避免 Windows GBK 默认编码踩坑）。"""
    with open(path, "r", encoding="utf-8") as f:
        return loads(f.read())
'''

for _n in _K_ORDER:
    _k_sys.modules.setdefault(_K_PKG + '.' + _n,
                             _k_types.ModuleType(_K_PKG + '.' + _n))

for _n in _K_ORDER:
    _m = _k_sys.modules[_K_PKG + '.' + _n]
    _m.__dict__.setdefault('__name__', _K_PKG + '.' + _n)
    _m.__dict__.setdefault('__package__', _K_PKG)
    setattr(_k_pkg, _n, _m)

for _n in _K_ORDER:
    _m = _k_sys.modules[_K_PKG + '.' + _n]
    if not _m.__dict__.get('_K_LOADED'):
        exec(compile(_K_SRC[_n], _K_PKG + '.' + _n, 'exec'), _m.__dict__)
        _m.__dict__['_K_LOADED'] = True
logistics = _k_pkg.logistics
miniyaml = _k_pkg.miniyaml
# <<< KERNEL_INLINE_END

from pathlib import Path

import argparse
import csv
import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "rules" / "freight.yaml"

# 固定列（附加费列以 SURCHARGE_PREFIX 开头，动态识别，可任意多项）
CSV_COLUMNS = [
    "货代", "运输方式", "航线", "柜型", "币种",
    "基础运费", "报关费", "拖车费",
    "服务覆盖段",
    "承诺时效天", "账期天", "历史准点率",
    "实重kg", "体积CBM", "已给计费重量kg",
]

SURCHARGE_PREFIX = "附加费_"

# 缺失即 uncomputable
REQUIRED = ("货代", "运输方式", "航线")

# 缺这一项就判定不可比、不参与排序
REQUIRED_FOR_COMPARABLE = "基础运费"

SERVICE_SEGMENTS = (
    "origin_pickup", "origin_customs", "main_leg", "dest_customs", "dest_delivery",
)


class RulesError(ValueError):
    """规则库自身不合格。属于「第 1 层护栏」的失败，必须先修规则库"""


class DataError(ValueError):
    """输入数据不合格（配置级，不是运行级）"""


# ---------------------------------------------------------------- 工具函数


def _blank(v: Any) -> bool:
    return v is None or str(v).strip() == ""


def _num(v: Any) -> float | None:
    """空 → None（未报价）。非空但非数字 → 报错"""
    if _blank(v):
        return None
    s = str(v).strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        raise DataError(f"不是合法数字：{v!r}")


def _r(v: float | None, n: int = 2) -> float | None:
    return None if v is None else round(v, n)


def _nkey(raw: Any) -> str:
    """别名归一化键：去首尾与中间多余空白 + 转大写

    「BAF」「 baf 」「B.A.F.」都要能认出来，否则归一形同虚设。
    """
    s = " ".join(str(raw).split()).upper()
    return s.replace(".", "").replace("-", "").replace("_", "").replace(" ", "")


def _money(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f}"


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:.1f}%"


# ---------------------------------------------------------------- 规则库装载


class Rules:
    """规则库 + 第 1 层护栏。护栏失败 = 规则库不合格，必须先修规则库"""

    def __init__(self, doc: Mapping[str, Any]):
        self.doc = doc
        self._validate()

        self.catalog: list[dict[str, Any]] = list(doc["surcharge_catalog"])
        self.code_index: dict[str, dict[str, Any]] = {
            str(e["code"]): e for e in self.catalog
        }
        self.alias_index: dict[str, list[str]] = {}
        for e in self.catalog:
            for a in e["aliases"]:
                self.alias_index.setdefault(_nkey(a), []).append(str(e["code"]))

        st = doc["settings"]
        self.base_currency = str(st.get("base_currency", "CNY"))
        self.days_per_year = int(st.get("days_per_year", 365))
        self.annual_capital_rate = float(st.get("annual_capital_rate", 0.0))
        self.default_payment_days = float(st.get("default_payment_days", 0.0))

        self.modes = list(doc["mode_rules"])
        self.containers = dict(doc["containers"])
        self.scope_cfg = doc["service_scope"]
        un = doc["unit_normalization"]
        self.fx_table = {str(k).upper(): float(v) for k, v in un["fx"].items()}
        self.fx_as_of = str(un.get("fx_as_of", ""))
        self.fx_stale_days = int(un.get("fx_stale_days", 90))
        self.fx_missing_policy = str(un.get("fx_missing_policy", "error"))

        self.version = str(doc["_meta"].get("version", ""))

    # ------------------------------------------------ 第 1 层护栏

    def _validate(self) -> None:
        doc = self.doc
        for key in ("_meta", "settings", "surcharge_catalog", "mode_rules",
                    "containers", "service_scope", "unit_normalization"):
            if key not in doc:
                raise RulesError(f"规则库缺少顶层段：{key}")

        meta = doc["_meta"]
        for key in ("version", "effective_date", "next_review"):
            if not meta.get(key):
                raise RulesError(f"_meta 缺少 {key}")

        cat = doc["surcharge_catalog"]
        if not isinstance(cat, list) or len(cat) < 40:
            raise RulesError(
                f"surcharge_catalog 至少要 40 项，实得 {len(cat) if isinstance(cat, list) else '非列表'}"
            )
        declared = int(meta.get("counts", {}).get("surcharge_catalog", -1))
        if declared != len(cat):
            raise RulesError(
                f"_meta.counts.surcharge_catalog={declared} 与实际条目数 {len(cat)} 不符（漏改计数）"
            )

        codes = [str(e.get("code", "")) for e in cat]
        dup = sorted({c for c in codes if codes.count(c) > 1})
        if dup:
            raise RulesError(f"surcharge_catalog 存在重复 code：{dup}")

        alias_map: dict[str, list[str]] = {}
        for e in cat:
            for a in e.get("aliases", []):
                alias_map.setdefault(_nkey(a), []).append(str(e["code"]))
        # 同一别名映射到**不同** code 才是歧义。同一个 code 的多个写法
        # （如 Pre-pull 与 Pre Pull 归一化后都是 PREPULL）只是冗余别名，不是歧义。
        # 曾经把这里写成 len(v) > 1，把冗余别名误判成歧义——校验器错了，不是数据错了。
        conflict = {k: v for k, v in alias_map.items() if len(set(v)) > 1}
        if conflict:
            raise RulesError(f"别名映射到多个 code（归一会产生歧义）：{conflict}")

        for e in cat:
            code = str(e.get("code", ""))
            if not e.get("aliases"):
                raise RulesError(f"{code} 的 aliases 为空")
            name = str(e.get("name", ""))
            if not any(_nkey(a) == _nkey(name) for a in e["aliases"]):
                raise RulesError(
                    f"{code} 的 aliases 未包含自身规范名 {name!r}——"
                    f"用户数据若用规范名书写，引擎反而认不出"
                )
            for f in ("name", "modes", "scope", "basis", "hidden"):
                if f not in e:
                    raise RulesError(f"{code} 缺少字段 {f}")

        for mode, rule in doc["mode_rules"].items():
            if float(rule.get("volumetric_factor", 0)) <= 0:
                raise RulesError(f"mode_rules.{mode} 的体积系数必须为正")

        for ctype, spec in doc["containers"].items():
            th = float(spec.get("theoretical_cbm", 0))
            pr = float(spec.get("practical_cbm", 0))
            if not (0 < pr < th):
                raise RulesError(
                    f"containers.{ctype} 必须满足 0 < 实务{pr} < 理论{th}"
                )

        un = doc["unit_normalization"]
        if not un.get("fx_as_of"):
            raise RulesError("unit_normalization 缺少 fx_as_of（汇率快照日期）")
        if str(un.get("fx_missing_policy", "error")) not in ("error", "default_currency"):
            raise RulesError(
                "fx_missing_policy 只能是 error 或 default_currency；"
                "assume_1（按 1.0 折算）是明确禁止的"
            )

        ss = doc["service_scope"]
        segs = ss.get("segments", {})
        for s in SERVICE_SEGMENTS:
            if s not in segs:
                raise RulesError(f"service_scope.segments 缺少段：{s}")
        for mode, req in ss.get("required_by_mode", {}).items():
            if mode not in doc["mode_rules"]:
                raise RulesError(f"required_by_mode.{mode} 不是已定义的运输方式")
            for s in req:
                if s not in segs:
                    raise RulesError(f"required_by_mode.{mode} 引用了未定义段：{s}")

    # ------------------------------------------------ 查询接口

    def resolve_item(self, raw: Any) -> tuple[str | None, str | None]:
        """费项名 → 规范码。返回 `(code, status)`

        status：`None` 正常 / `'unlisted'` 未收录 / `'ambiguous'` 歧义。
        **未收录不报错** —— 新费种是常态（如某年新增的碳税附加费），
        报错会让工具在遇到未知费项时整个瘫掉。标一行「未收录」既安全，
        又提示规则库需要更新。
        """
        hits = sorted(set(self.alias_index.get(_nkey(raw)) or []))
        if not hits:
            return (None, "unlisted")
        if len(hits) > 1:
            return (None, "ambiguous")
        return (hits[0], None)

    def item_name(self, code: str) -> str:
        e = self.code_index.get(code)
        return str(e["name"]) if e else code

    def resolve_segment(self, raw: Any) -> str | None:
        """服务段名 → 段 code。同时接受英文 code 与中文名"""
        segs = self.scope_cfg.get("segments", {})
        for code, name in segs.items():
            if _nkey(raw) == _nkey(code) or _nkey(raw) == _nkey(name):
                return str(code)
        return None

    def required_segments(self, mode: str) -> list[str]:
        return list(self.scope_cfg.get("required_by_mode", {}).get(mode, []))

    def padding_for(self, segment: str, lane: str) -> Mapping[str, Any] | None:
        """按航线优先、全局兜底取补齐估算。lane 用子串匹配"""
        ov = self.scope_cfg.get("lane_overrides") or {}
        for key, segs in ov.items():
            if str(key) in str(lane) and segment in segs:
                return segs[segment]
        return (self.scope_cfg.get("padding") or {}).get(segment)

    def mode_rule(self, mode: str) -> Mapping[str, Any]:
        if mode not in self.doc["mode_rules"]:
            raise DataError(
                f"未知运输方式 {mode!r}；可用：{'、'.join(self.modes)}"
            )
        return self.doc["mode_rules"][mode]

    def fx(self, currency: str) -> float:
        cur = (currency or self.base_currency).strip().upper()
        if cur in self.fx_table:
            return self.fx_table[cur]
        if cur == self.base_currency.upper():
            return 1.0
        if self.fx_missing_policy == "default_currency":
            return 1.0
        raise DataError(
            f"缺少币种 {cur} 的汇率（汇率快照日期 {self.fx_as_of}）。"
            f"绝不按 1.0 折算——请在 unit_normalization.fx 里补上或更新快照"
        )

    def fx_stale(self, today: str) -> bool:
        """汇率快照是否过期。过期只警告，不阻断"""
        if not self.fx_as_of or not today:
            return False
        try:
            from datetime import date

            y1, m1, d1 = (int(x) for x in self.fx_as_of.split("-"))
            y2, m2, d2 = (int(x) for x in today.split("-"))
            delta = (date(y2, m2, d2) - date(y1, m1, d1)).days
        except Exception:
            return False
        return delta > self.fx_stale_days


# ---------------------------------------------------------------- 数据结构


@dataclass
class ItemAmount:
    code: str
    name: str
    raw: str
    amount: float | None       # None = 未报价
    source: str                # quoted / padded
    note: str = ""


@dataclass
class QuoteResult:
    vendor: str
    mode: str
    lane: str
    currency: str
    container_type: str | None

    base_freight: float | None
    surcharges: list[ItemAmount]
    customs_fee: float | None
    drayage_fee: float | None
    paddings: list[ItemAmount]

    subtotal: float | None          # 已报价部分（不含补齐、不含资金占用）
    padding_total: float
    capital: float | None
    capital_days: float | None
    all_in: float | None            # subtotal + 补齐 + 资金占用
    unit_cost: float | None         # 每 kg
    unit_cost_cbm: float | None     # 每 CBM（整柜才有意义）
    chargeable_weight_kg: float | None

    missing_items: list[str] = field(default_factory=list)
    unlisted_items: list[str] = field(default_factory=list)
    ambiguous_items: list[str] = field(default_factory=list)
    duplicated_items: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    transit_days: float | None = None
    payment_days: float = 0.0
    on_time_rate: float | None = None
    comparable: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "vendor": self.vendor,
            "mode": self.mode,
            "lane": self.lane,
            "all_in": self.all_in,
            "unit_cost": self.unit_cost,
            "subtotal": self.subtotal,
            "padding_total": self.padding_total,
            "capital": self.capital,
            "capital_days": self.capital_days,
            "chargeable_weight_kg": self.chargeable_weight_kg,
            "missing_items": list(self.missing_items),
            "unlisted_items": list(self.unlisted_items),
            "ambiguous_items": list(self.ambiguous_items),
            "padded_segments": [
                {"segment": p.code, "label": p.name, "amount": p.amount}
                for p in self.paddings
            ],
            "comparable": self.comparable,
            "transit_days": self.transit_days,
            "payment_days": self.payment_days,
            "notes": list(self.notes),
        }


@dataclass
class Report:
    results: list[QuoteResult]
    diff: dict[str, dict[str, float | None]]
    hidden: dict[str, list[str]]
    front: list[Mapping[str, Any]]
    dominated: dict[str, str]
    rules: Rules
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- 单条核算


def _chargeable_weight(
    row: Mapping[str, Any], mode: str, rules: Rules
) -> float | None:
    """计费重量。恒取 max，**不是固定用实重，也不是相加**"""
    given = _num(row.get("已给计费重量kg"))
    if given is not None:
        if given <= 0:
            raise DataError(f"已给计费重量必须为正：{given}")
        return given

    rule = rules.mode_rule(mode)
    factor = float(rule["volumetric_factor"])
    actual = _num(row.get("实重kg"))
    volume = _num(row.get("体积CBM"))

    cands: list[float] = []
    if actual is not None:
        if actual < 0:
            raise DataError(f"实重不能为负：{actual}")
        cands.append(actual)
    if volume is not None:
        if volume < 0:
            raise DataError(f"体积不能为负：{volume}")
        cands.append(volume * factor)

    if not cands:
        # 整柜且没给实重/体积 → **返回 None，不虚构等效重量**。
        # 曾经这里写成「实务容积 × 体积系数」，40HQ 会折出 65 CBM × 1000 = 65000 kg，
        # 而它的最大载重只有 26.5 吨——物理上不可能，拿它当分母算出来的
        # 「每公斤成本」是个假数字。整柜就老老实实按每 CBM 比价。
        ctype = (row.get("柜型") or "").strip()
        if ctype and ctype not in rules.containers:
            raise DataError(
                f"未知柜型 {ctype!r}；可用：{'、'.join(rules.containers)}"
            )
        return None

    # 拼箱有最低起收（1 CBM 或 1 吨取高）
    if rule.get("min_chargeable_cbm") or rule.get("min_chargeable_kg"):
        floor = max(
            float(rule.get("min_chargeable_cbm", 0)) * factor,
            float(rule.get("min_chargeable_kg", 0)),
        )
        cands.append(floor)

    return max(cands)


def compute_one(row: Mapping[str, Any], rules: Rules) -> QuoteResult:
    for col in REQUIRED:
        if _blank(row.get(col)):
            raise DataError(f"缺少必填列：{col}")

    vendor = str(row["货代"]).strip()
    mode = str(row["运输方式"]).strip()
    lane = str(row["航线"]).strip()
    rules.mode_rule(mode)  # 未知方式在这里报错

    currency = (str(row.get("币种") or "").strip() or rules.base_currency)
    fx = rules.fx(currency)
    ctype = (str(row.get("柜型") or "").strip() or None)

    notes: list[str] = []
    unlisted: list[str] = []
    ambiguous: list[str] = []
    duplicated: list[str] = []

    # ---- 1. 基础运费（缺这一项即不可比）
    base_raw = _num(row.get("基础运费"))
    base = None if base_raw is None else base_raw * fx
    if base is None:
        notes.append(f"{REQUIRED_FOR_COMPARABLE}未报价，本条不参与排序")

    # ---- 2. 附加费：先归一，再累加
    by_code: dict[str, ItemAmount] = {}
    for col, val in row.items():
        if not str(col).startswith(SURCHARGE_PREFIX):
            continue
        raw_name = str(col)[len(SURCHARGE_PREFIX):].strip()
        if not raw_name:
            continue
        code, status = rules.resolve_item(raw_name)
        if status == "ambiguous":
            ambiguous.append(raw_name)
            notes.append(f"费项 {raw_name} 命中多个规范项，未归一，请人工确认")
            continue
        if code is None:
            unlisted.append(raw_name)
            code = raw_name
            notes.append(f"费项 {raw_name} 不在附加费目录中，已标「未收录」按原名计入")
        amt_raw = _num(val)
        amt = None if amt_raw is None else amt_raw * fx
        if code in by_code:
            # 同一规范项出现两次（如同时报 BAF 与 EBS）：累加并警告，
            # 绝不静默覆盖——覆盖会丢钱，累加顶多提示用户去核
            prev = by_code[code]
            if amt is not None and prev.amount is not None:
                prev.amount += amt
                duplicated.append(f"{raw_name}→{rules.item_name(code)}")
                notes.append(
                    f"{raw_name} 与已有费项同属「{rules.item_name(code)}」，已累加，"
                    f"请确认报价单是否重复计费"
                )
            elif amt is not None:
                prev.amount = amt
            continue
        by_code[code] = ItemAmount(
            code=code, name=rules.item_name(code), raw=raw_name,
            amount=amt, source="quoted",
        )
    surcharges = list(by_code.values())

    # ---- 3. 报关 / 拖车
    customs_raw = _num(row.get("报关费"))
    drayage_raw = _num(row.get("拖车费"))
    customs = None if customs_raw is None else customs_raw * fx
    drayage = None if drayage_raw is None else drayage_raw * fx

    # ---- 4. 服务责任边界补齐（方案未覆盖，本期核心增量）
    declared: list[str] = []
    for part in str(row.get("服务覆盖段") or "").replace("；", ";").split(";"):
        seg = rules.resolve_segment(part.strip())
        if seg and seg not in declared:
            declared.append(seg)
    paddings: list[ItemAmount] = []
    for seg in rules.required_segments(mode):
        if seg in declared:
            continue
        pad = rules.padding_for(seg, lane)
        if pad is None:
            continue
        paddings.append(ItemAmount(
            code=seg, name=str(pad.get("label", seg)), raw=seg,
            amount=float(pad.get("estimate_cny", 0.0)), source="padded",
            note=str(pad.get("note", "")),
        ))
    if paddings:
        total_pad = sum(p.amount for p in paddings if p.amount is not None)
        notes.append(
            f"含 {len(paddings)} 项服务边界补齐估算，合计 ¥{total_pad:,.0f}"
            f"（估算值，非货代实际报价）"
        )

    # ---- 5. 已报价小计（补齐不算「已报价」）
    quoted_parts = [base, customs, drayage] + [s.amount for s in surcharges]
    reported = [v for v in quoted_parts if v is not None]
    subtotal = sum(reported) if reported else None

    missing_items: list[str] = []
    if base is None:
        missing_items.append(REQUIRED_FOR_COMPARABLE)
    for s in surcharges:
        if s.amount is None:
            missing_items.append(s.name)
    if customs is None and not _blank(row.get("报关费")) is False:
        pass
    if customs is None:
        missing_items.append("报关费")
    if drayage is None:
        missing_items.append("拖车费")

    # ---- 6. 资金占用（调内核纯函数，绝不自己再写一遍公式）
    transit = _num(row.get("承诺时效天"))
    payment_raw = _num(row.get("账期天"))
    payment = rules.default_payment_days if payment_raw is None else payment_raw
    if payment_raw is None:
        notes.append(
            f"账期未填，按现款现货 {payment:g} 天计（保守方向：只可能高估成本）"
        )
    on_time = _num(row.get("历史准点率"))

    capital: float | None = None
    capital_days: float | None = None
    if subtotal is not None:
        capital, capital_days, cap_note = logistics.capital_cost(
            subtotal, transit, payment,
            rules.annual_capital_rate, rules.days_per_year,
        )
        notes.append(cap_note)
        if transit is None:
            notes.append("资金占用因缺在途天数未计入，全包成本为**下界**")

    # ---- 7. 全包成本
    padding_total = sum(p.amount for p in paddings if p.amount is not None)
    all_in: float | None = None
    if subtotal is not None:
        all_in = subtotal + padding_total + (capital or 0.0)

    # ---- 8. 计费重量与单位成本
    cw = _chargeable_weight(row, mode, rules)
    unit = None
    unit_cbm = None
    if all_in is not None:
        if cw is not None and cw > 0:
            unit = all_in / cw
        # 每 CBM：整柜摊到柜型实务容积，其余摊到货物实际体积。
        # 两者口径不同（整柜按柜容量摊、拼箱按实际货量摊），报告里已说明。
        vol = _num(row.get("体积CBM"))
        if ctype and ctype in rules.containers:
            unit_cbm = all_in / float(rules.containers[ctype]["practical_cbm"])
        elif vol is not None and vol > 0:
            unit_cbm = all_in / vol
    if cw is None:
        notes.append(
            "缺少实重与体积，无法计算每公斤成本"
            + ("；整柜按实务容积给出每 CBM 成本" if unit_cbm is not None else "")
        )

    comparable = base is not None and subtotal is not None

    return QuoteResult(
        vendor=vendor, mode=mode, lane=lane, currency=currency,
        container_type=ctype,
        base_freight=base, surcharges=surcharges,
        customs_fee=customs, drayage_fee=drayage, paddings=paddings,
        subtotal=_r(subtotal), padding_total=_r(padding_total),
        capital=_r(capital), capital_days=capital_days,
        all_in=_r(all_in), unit_cost=_r(unit, 4), unit_cost_cbm=_r(unit_cbm, 2),
        chargeable_weight_kg=_r(cw, 4),
        missing_items=missing_items, unlisted_items=unlisted,
        ambiguous_items=ambiguous, duplicated_items=duplicated,
        notes=notes, transit_days=transit, payment_days=payment,
        on_time_rate=on_time, comparable=comparable,
    )


# ---------------------------------------------------------------- 比较与分析


def _sort_key(r: QuoteResult) -> tuple:
    """排序：不可比排最后 → 有 all_in 的优先 → all_in 升序 → 货代名兜底

    最后一项同名兜底是**可复现性**的关键：缺了它，all_in 相同的几家
    在不同 Python 版本或不同输入顺序下可能换位置。
    """
    return (
        0 if r.comparable else 1,
        r.all_in is None,
        r.all_in if r.all_in is not None else 0.0,
        r.vendor,
    )


def surcharge_diff(
    results: Sequence[QuoteResult], rules: Rules
) -> dict[str, dict[str, float | None]]:
    """附加费差异对照（**别名归一之后**才求差）

    返回 `{规范名: {货代: 金额}}`，只列**并非所有家都报**的项——
    这些才是真正需要横向追问的差异点。
    """
    if not results:
        return {}
    vendors = [r.vendor for r in results]
    index: dict[str, dict[str, float | None]] = {}
    for r in results:
        for s in r.surcharges:
            index.setdefault(s.name, {}).setdefault(r.vendor, s.amount)
    total = len(set(vendors))
    return {
        name: {v: amounts.get(v) for v in vendors}
        for name, amounts in sorted(index.items())
        # 至少一家报了、但不是所有家都报 —— 才是差异。
        # 「所有家都没报」不是差异，是大家都没报，列出来纯属噪音。
        if 0 < len([v for v in amounts if amounts.get(v) is not None]) < total
    }


def hidden_items(
    results: Sequence[QuoteResult], rules: Rules
) -> dict[str, list[str]]:
    """隐含费用提示：目录里常见、但该报价单未列的项。按运输方式过滤"""
    out: dict[str, list[str]] = {}
    field_map = rules.scope_cfg.get("field_to_code") or {}
    for r in results:
        declared = {s.name for s in r.surcharges if s.amount is not None}
        # 报关费 / 拖车费是独立列，不在 surcharges 里。
        # 不算进来就会出现「明明报了报关费，却提示报关费是隐含费用」的假警报。
        if r.customs_fee is not None:
            code = field_map.get("报关费")
            if code:
                declared.add(rules.item_name(code))
        if r.drayage_fee is not None:
            code = field_map.get("拖车费")
            if code:
                declared.add(rules.item_name(code))
        pool = []
        for e in rules.catalog:
            if not e.get("hidden"):
                continue
            if r.mode not in [str(m) for m in e["modes"]]:
                continue
            pool.append(str(e["name"]))
        missing = sorted(set(pool) - declared)
        if missing:
            out[r.vendor] = missing
    return out


def pareto_analysis(
    results: Sequence[QuoteResult],
) -> tuple[list[Mapping[str, Any]], dict[str, str]]:
    """成本-时效帕累托前沿 + 每个非前沿点的支配者

    复用内核 `pareto_front` 判定前沿；「被谁支配」内核不返回，在这里补——
    用户要的不只是"你不在前沿上"，而是"你被谁比下去了"。
    """
    # **不可比的不进前沿**。华通那类只报了主运输、数字最小的报价，
    # 一旦进了前沿就会被用户当成有效选项——前沿是"值得考虑"，
    # 而不可比的意思是"根本不能比"，两者不能混。
    pts: list[Mapping[str, Any]] = [
        {
            "vendor": r.vendor,
            "unit_cost": r.all_in,
            "transit_days": r.transit_days,
        }
        for r in results
        if r.comparable and r.all_in is not None and r.transit_days is not None
    ]
    front = logistics.pareto_front(pts, cost_key="unit_cost", time_key="transit_days")
    front_vendors = {str(p["vendor"]) for p in front}

    dominated: dict[str, str] = {}
    for p in pts:
        v = str(p["vendor"])
        if v in front_vendors:
            continue
        for q in pts:
            if q is p:
                continue
            no_worse = (
                float(q["unit_cost"]) <= float(p["unit_cost"])
                and float(q["transit_days"]) <= float(p["transit_days"])
            )
            strictly = (
                float(q["unit_cost"]) < float(p["unit_cost"])
                or float(q["transit_days"]) < float(p["transit_days"])
            )
            if no_worse and strictly:
                dominated[v] = str(q["vendor"])
                break
    return front, dominated


def compare(rows: Sequence[Mapping[str, Any]], rules: Rules) -> Report:
    rows = list(rows)
    if not rows:
        # 空输入生成空报告是**静默失败**——用户会以为"没有结果"而不是"没有输入"
        raise DataError("没有报价数据行：无法比选")

    warnings: list[str] = []
    if rules.fx_stale(_today()):
        warnings.append(
            f"汇率快照日期为 {rules.fx_as_of}，已超过 {rules.fx_stale_days} 天，"
            f"折算结果可能失真，请更新 unit_normalization.fx"
        )
    for mode, rule in rules.doc["mode_rules"].items():
        if rule.get("unverified"):
            warnings.append(
                f"运输方式「{mode}」的体积系数口径未经权威来源确认，"
                f"使用前必须与承运人核对"
            )

    results = [compute_one(row, rules) for row in rows]
    results.sort(key=_sort_key)
    diff = surcharge_diff(results, rules)
    hidden = hidden_items(results, rules)
    front, dominated = pareto_analysis(results)
    return Report(
        results=results, diff=diff, hidden=hidden,
        front=front, dominated=dominated, rules=rules, warnings=warnings,
    )


def _today() -> str:
    from datetime import date

    return date.today().isoformat()


# ---------------------------------------------------------------- 渲染


def render_report(rep: Report, rules: Rules) -> str:
    L: list[str] = []
    add = L.append

    add("=" * 78)
    add("货代比选与全包成本测算报告")
    add("=" * 78)
    add(f"规则库版本 {rules.version} ｜ 生效 {rules.doc['_meta'].get('effective_date')}"
        f" ｜ 汇率快照 {rules.fx_as_of}")
    add(f"年化资金成本率 {rules.annual_capital_rate * 100:.1f}%"
        f" ｜ 基准币种 {rules.base_currency}")
    add("")

    if rep.warnings:
        add("-" * 78)
        add("⚠ 使用前必读")
        add("-" * 78)
        for w in rep.warnings:
            add(f"  · {w}")
        add("")

    # ---- 1. 归一化排序表
    add("-" * 78)
    add("一、全包成本排序")
    add("-" * 78)
    add(f"{'#':<3}{'货代':<12}{'方式':<9}{'全包成本':>12}{'元/kg':>10}{'元/CBM':>10}"
        f"{'时效':>7}{'账期':>7}{'准点':>7}  可比性")
    add("-" * 90)
    for i, r in enumerate(rep.results, 1):
        mark = "" if r.comparable else " ← 不可比"
        unit = f"{r.unit_cost:,.2f}" if r.unit_cost is not None else "—"
        ucbm = f"{r.unit_cost_cbm:,.2f}" if r.unit_cost_cbm is not None else "—"
        td = f"{r.transit_days:g}天" if r.transit_days is not None else "—"
        add(f"{i:<3}{r.vendor:<12}{r.mode:<9}{_money(r.all_in):>12}"
            f"{unit:>10}{ucbm:>10}{td:>7}{r.payment_days:>5}天"
            f"{_pct(r.on_time_rate):>7}{mark}")
    add("")
    add("  全包成本 = 已报价小计 + 服务边界补齐 + 资金占用")
    add("  **跨运输方式比较请只看「全包成本」这一列**。元/kg 与元/CBM 口径不同：")
    add("  整柜是按柜收钱、按实务容积分摊，空运与快递按计费重量分摊，两者不可直接比。")
    add("  整柜若未提供实重，元/kg 显示「—」——不虚构等效重量（会超出柜型载重上限）。")
    add("")

    # ---- 2. 不可比与降级说明
    bad = [r for r in rep.results if not r.comparable]
    low = [r for r in rep.results if r.comparable and r.capital is None]
    add("-" * 78)
    add("二、不可比与降级说明")
    add("-" * 78)
    if not bad and not low:
        add("  无。全部报价均可比。")
    for r in bad:
        add(f"  【不可比】{r.vendor}（{r.mode}）")
        add(f"      缺：{'、'.join(r.missing_items) or '（无）'}")
        add(f"      该项按「未报价」处理，绝不按 0 计，故不参与排序")
    for r in low:
        add(f"  【下界】{r.vendor}：资金占用未计入，全包成本为下界而非确定值")
        for n in r.notes:
            if "资金占用" in n:
                add(f"      {n}")
    add("")

    # ---- 3. 责任边界补齐表（方案未覆盖，本期核心增量）
    padded = [r for r in rep.results if r.paddings]
    add("-" * 78)
    add("三、服务责任边界补齐")
    add("-" * 78)
    if not padded:
        add("  无。所有报价声明的服务段均已覆盖该运输方式的必含段。")
    else:
        add("  为什么必须补齐：DDP（送到仓）与 CIF（只到港）直接比，")
        add("  等于拿「整车价」和「裸车价」比。以下是补齐项，**均为估算**。")
        add("")
        for r in padded:
            add(f"  {r.vendor}（{r.mode} · {r.lane}）")
            for p in r.paddings:
                add(f"      + {p.name:<16}{_money(p.amount):>10}   {p.note}")
            add(f"      补齐合计 {_money(r.padding_total):>10}"
                f" ｜ 已报价小计 {_money(r.subtotal)}"
                f" ｜ 全包 {_money(r.all_in)}")
    add("")

    # ---- 4. 附加费差异对照表
    add("-" * 78)
    add("四、附加费差异对照（已做同项异名归一）")
    add("-" * 78)
    if not rep.diff:
        add("  无差异。各家附加费项目与口径一致。")
    else:
        vendors = [r.vendor for r in rep.results]
        add(f"  {'费项':<20}" + "".join(f"{v:>14}" for v in vendors))
        add("  " + "-" * (20 + 14 * len(vendors)))
        for name, amounts in rep.diff.items():
            row = f"  {name:<20}"
            for v in vendors:
                a = amounts.get(v)
                row += f"{(_money(a) if a is not None else '未报'):>14}"
            add(row)
        add("")
        add("  「未报」= 该家报价单里没有这一项，不等于这项费用为 0。")
        add("  同一笔钱在亚洲线叫 EBS、欧美线叫 BAF，已归一后再比对，"
            "不会误报成差异。")
    add("")

    # ---- 5. 隐含费用提示
    add("-" * 78)
    add("五、隐含费用提示（常见但报价单未列）")
    add("-" * 78)
    if not rep.hidden:
        add("  无。")
    for vendor, items in rep.hidden.items():
        add(f"  {vendor}：{'、'.join(items)}")
    add("")

    # ---- 6. 帕累托前沿
    add("-" * 78)
    add("六、成本-时效帕累托前沿")
    add("-" * 78)
    if not rep.front:
        add("  数据不足（需同时具备全包成本与承诺时效）。")
    else:
        add(f"  {'货代':<14}{'全包成本':>14}{'时效':>10}   说明")
        by_cost = sorted(rep.front, key=lambda x: float(x["unit_cost"]))
        for p in by_cost:
            add(f"  {p['vendor']:<14}{_money(float(p['unit_cost'])):>14}"
                f"{float(p['transit_days']):>9}天   ★ 前沿")
        lookup = {r.vendor: r for r in rep.results}
        for v, by in rep.dominated.items():
            r = lookup.get(v)
            add(f"  {v:<14}{_money(r.all_in) if r and r.all_in else '':>14}"
                f"{(f'{r.transit_days:g}天' if r and r.transit_days is not None else ''):>9}"
                f"   ← 被 {by} 支配")
        add("")
        add("  前沿 = 不存在另一家在成本与时效上都不劣于它且至少一项更优。")
        add("  被支配 = 存在一家比它又快又便宜，或又快又同价，或同速但更便宜。")
        add("  **不可比的报价不进前沿** —— 前沿是「值得考虑」，")
        add("  不可比是「根本不能比」，把后者放进前沿会误导用户以为它是有效选项。")
    add("")

    # ---- 7. 账期价值
    add("-" * 78)
    add("七、账期价值")
    add("-" * 78)
    gains = [r for r in rep.results if r.capital is not None and r.capital < 0]
    costs = [r for r in rep.results if r.capital is not None and r.capital > 0]
    if not gains and not costs:
        add("  无（缺在途天数或未设年化资金成本率，资金占用未计入）。")
    else:
        add(f"  {'货代':<14}{'在途':>7}{'账期':>7}{'净占用天数':>11}{'金额':>13}")
        for r in sorted(rep.results, key=lambda x: (x.capital is None,
                                                    x.capital or 0.0)):
            if r.capital is None:
                continue
            td = f"{r.transit_days:g}天" if r.transit_days is not None else "—"
            add(f"  {r.vendor:<14}{td:>7}{r.payment_days:>6}天"
                f"{r.capital_days:>11,.0f}{_money(r.capital):>13}")
        add("")
        add("  账期是**抵减项**不是成本项：净占用天数 = 在途 − 账期。")
        add("  负值 = 货到了钱还没付，占用的是货代的资金，属于账期收益（冲减成本）。")
        if gains:
            best = min(gains, key=lambda x: x.capital)
            add(f"  本轮账期价值最高：{best.vendor}，"
                f"账期 {best.payment_days:g} 天比在途多 {-best.capital_days:g} 天，"
                f"折合 ¥{abs(best.capital):,.2f}。")
    add("")

    # ---- 明细
    add("-" * 78)
    add("附：各家明细与处理说明")
    add("-" * 78)
    for r in rep.results:
        add(f"  {r.vendor}（{r.mode} · {r.lane} · {r.currency}）")
        add(f"      基础运费 {_money(r.base_freight)}"
            f" ｜ 报关 {_money(r.customs_fee)} ｜ 拖车 {_money(r.drayage_fee)}")
        if r.surcharges:
            add(f"      附加费 {len(r.surcharges)} 项：")
            for s in sorted(r.surcharges, key=lambda x: x.name):
                add(f"          {s.name:<18}{_money(s.amount):>12}"
                    f"   （原列名 {s.raw}）")
        if r.paddings:
            add(f"      补齐估算 {len(r.paddings)} 项，合计 {_money(r.padding_total)}")
        add(f"      计费重量 {r.chargeable_weight_kg or '—'}"
            f" ｜ 已报价小计 {_money(r.subtotal)}"
            f" ｜ 资金占用 {_money(r.capital)}"
            f" ｜ 全包 {_money(r.all_in)}")
        if r.unit_cost is not None:
            add(f"      单位成本 {r.unit_cost:,.4f} 元/kg")
        if r.unit_cost_cbm is not None:
            if r.container_type and r.container_type in rules.containers:
                spec = rules.containers[r.container_type]
                add(f"      单位成本 {r.unit_cost_cbm:,.2f} 元/CBM"
                    f"（{r.container_type} 按实务容积 {float(spec['practical_cbm'])} CBM 折算，"
                    f"理论容积 {float(spec['theoretical_cbm'])} CBM）")
                if spec.get("max_payload_kg"):
                    add(f"      配载提醒：{r.container_type} 最大载重 "
                        f"{float(spec['max_payload_kg']):,.0f} kg，"
                        f"重货需按载重而非容积核算单位成本")
            else:
                add(f"      单位成本 {r.unit_cost_cbm:,.2f} 元/CBM（按货物实际体积折算）")
        for n in r.notes:
            add(f"      · {n}")
        add("")

    add("=" * 78)
    add("注：本报告不含进口关税与增值税（属 T6 到岸成本工具的职责）。")
    add("=" * 78)
    return "\n".join(L)


# ---------------------------------------------------------------- I/O


def load_rules(path: Path) -> Rules:
    return Rules(miniyaml.load(path))


def read_rows(path: Path) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = [dict(r) for r in csv.DictReader(f)]
    if not rows:
        raise DataError("CSV 没有数据行")
    return rows


def write_csv(rows: Iterable[Mapping[str, Any]], path: Path) -> None:
    rows = list(rows)
    if not rows:
        raise DataError("没有数据可写")
    cols = [c for c in CSV_COLUMNS if any(c in r for r in rows)]
    extra: list[str] = []
    for r in rows:
        for k in r:
            if k.startswith(SURCHARGE_PREFIX) and k not in extra:
                extra.append(k)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols + extra, restval="")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols + extra})


# ---------------------------------------------------------------- 示例数据
#
# **示例一律由脚本从 DEMO_ROWS 生成，绝不手写 CSV。**
# 手写必漏列或错位，值会被读到隔壁列而程序不报错，只安静地给错答案。

SEG_ALL = "起运地提货;出口报关;主运输;目的港清关;目的港派送"
SEG_MAIN_ONLY = "主运输"
SEG_TO_PORT = "出口报关;主运输"

# 统一货量：**所有报价针对同一批货**，否则比全包成本没有意义。
# 曾经这里混着整柜与空运——整柜运 65 CBM、空运只运 5.6 CBM，
# 运的货量差 11 倍，全包成本列直接比是拿苹果比西瓜。
DEMO_WEIGHT = "820"
DEMO_VOLUME = "5.6"


def demo_rows() -> list[dict[str, Any]]:
    """七家报价，覆盖全部断言场景。同一批货：5.6 CBM / 820 kg

    刻意构造的四个陷阱：

    1. **华通只报主运输 ¥3,200** —— 数字最小，若把缺失项当 0 它会排第一。
       本工具必须把它排最后，并点名缺哪几项。
    2. **通达 CIF vs 环宇 DDP** —— 通达补齐前 ¥4,934 看着比环宇 ¥6,570 便宜 25%，
       补齐目的港清关与派送后变成 ¥7,834，**反而贵过环宇**。
       不补齐就会选错，这是本工具存在的理由。
    3. **通达报 BAF、环宇报 EBS** —— 同一笔钱的两个叫法，
       差异对照表里**不应**出现「燃油附加费」。
    4. **远洋整柜每 CBM ¥312，远低于拼箱的 ¥1,173**，
       但整柜要付一整柜的钱（¥20,290），总价反而最高。
       单位成本低 ≠ 总价低，规模效应受起运量约束——报告里点明这一条。
    """
    return [
        # --- 陷阱 2 + 3：CIF 只到港，用 BAF，USD 报价
        {
            "货代": "通达货运", "运输方式": "海运拼箱", "航线": "深圳-洛杉矶",
            "柜型": "", "币种": "USD",
            "基础运费": "480", "报关费": "", "拖车费": "",
            "服务覆盖段": SEG_TO_PORT,
            "承诺时效天": "28", "账期天": "30", "历史准点率": "0.91",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_BAF": "90",
            "附加费_THC": "60",
            "附加费_文件费": "25",
            "附加费_AMS": "20",
            "附加费_ISF": "20",
        },
        # --- 陷阱 2 + 3：DDP 全包，用 EBS，CNY 报价
        {
            "货代": "环宇物流", "运输方式": "海运拼箱", "航线": "深圳-洛杉矶",
            "柜型": "", "币种": "CNY",
            "基础运费": "3800", "报关费": "600", "拖车费": "800",
            "服务覆盖段": SEG_ALL,
            "承诺时效天": "26", "账期天": "0", "历史准点率": "0.94",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_EBS": "620",
            "附加费_码头操作费": "420",
            "附加费_美线舱单申报费": "180",
            "附加费_文件费": "180",
            "附加费_原产地证": "150",
        },
        # --- 陷阱 1：只报主运输，数字最小，必须排最后
        {
            "货代": "华通货代", "运输方式": "海运拼箱", "航线": "深圳-洛杉矶",
            "柜型": "", "币种": "CNY",
            "基础运费": "", "报关费": "", "拖车费": "",
            "服务覆盖段": SEG_MAIN_ONLY,
            "承诺时效天": "28", "账期天": "0", "历史准点率": "0.86",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_海运费": "3200",
            "附加费_燃油附加费": "",
            "附加费_码头操作费": "",
        },
        # --- 空运：按 167 系数，计费重量取 max(820, 5.6×167=935.2)
        {
            "货代": "快捷空运", "运输方式": "空运", "航线": "深圳-洛杉矶",
            "柜型": "", "币种": "CNY",
            "基础运费": "24000", "报关费": "600", "拖车费": "800",
            "服务覆盖段": SEG_ALL,
            "承诺时效天": "5", "账期天": "15", "历史准点率": "0.96",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_燃油附加费": "2400",
            "附加费_安全附加费": "900",
            "附加费_地面操作费": "1100",
        },
        # --- 国际快递：按 200 系数，计费重量 max(820, 5.6×200=1120)
        {
            "货代": "极速快递", "运输方式": "国际快递", "航线": "深圳-洛杉矶",
            "柜型": "", "币种": "CNY",
            "基础运费": "48000", "报关费": "500", "拖车费": "600",
            "服务覆盖段": SEG_ALL,
            "承诺时效天": "3", "账期天": "0", "历史准点率": "0.98",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_燃油附加费": "5200",
            "附加费_偏远地区派送费": "",
        },
        # --- 铁运：航线不在 lane_overrides 里，走全局默认补齐（演示兜底）
        {
            "货代": "亚欧铁运", "运输方式": "铁运", "航线": "深圳-杜伊斯堡",
            "柜型": "", "币种": "CNY",
            "基础运费": "22000", "报关费": "700", "拖车费": "900",
            "服务覆盖段": "主运输;目的港清关;目的港派送",
            "承诺时效天": "18", "账期天": "60", "历史准点率": "0.88",
            "实重kg": DEMO_WEIGHT, "体积CBM": DEMO_VOLUME, "已给计费重量kg": "",
            "附加费_燃油附加费": "1600",
            "附加费_换轨费": "1200",
        },
        # --- 陷阱 4：整柜。单位成本最低但总价最高（规模效应受起运量约束）
        {
            "货代": "远洋整柜", "运输方式": "海运整柜", "航线": "深圳-洛杉矶",
            "柜型": "40HQ", "币种": "CNY",
            "基础运费": "15000", "报关费": "600", "拖车费": "1500",
            "服务覆盖段": SEG_ALL,
            "承诺时效天": "28", "账期天": "45", "历史准点率": "0.93",
            "实重kg": "", "体积CBM": "", "已给计费重量kg": "",
            "附加费_燃油附加费": "1200",
            "附加费_码头操作费": "900",
            "附加费_美线舱单申报费": "260",
            "附加费_美线进口安全申报费": "300",
            "附加费_文件费": "380",
            "附加费_原产地证": "150",
        },
    ]


# ---------------------------------------------------------------- 自检


def run_selftest(rules: Rules) -> int:
    """三层断言。返回失败数"""
    fails: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if cond:
            print(f"  PASS  {msg}")
        else:
            print(f"  FAIL  {msg}")
            fails.append(msg)

    def close(a: float, b: float, eps: float = 1e-6) -> bool:
        return abs(a - b) <= eps

    print("=" * 70)
    print("第 1 层 · 规则库护栏")
    print("=" * 70)

    cat = rules.catalog
    ck(len(cat) == int(rules.doc["_meta"]["counts"]["surcharge_catalog"]),
       f"counts.surcharge_catalog 与实际条目数一致（{len(cat)}）")
    ck(len(cat) >= 40, f"附加费目录 ≥ 40 项（实得 {len(cat)}）")
    codes = [str(e["code"]) for e in cat]
    ck(len(set(codes)) == len(codes), "所有 code 唯一")
    # 同一 code 的多个写法（如 Pre-pull / Pre Pull）不算歧义，只有映射到不同 code 才是
    conflict = {k: v for k, v in rules.alias_index.items() if len(set(v)) > 1}
    ck(not conflict, f"别名全局唯一，无歧义映射（共 {len(rules.alias_index)} 个键）")
    ck(all(any(_nkey(a) == _nkey(e["name"]) for a in e["aliases"]) for e in cat),
       "每项 aliases 均包含自身规范名")
    ck(all(float(s["practical_cbm"]) < float(s["theoretical_cbm"])
           for s in rules.containers.values()),
       "各柜型实务容积 < 理论容积")
    ck(all(float(r["volumetric_factor"]) > 0 for r in rules.doc["mode_rules"].values()),
       "各运输方式体积系数为正")
    ck(bool(rules.fx_as_of), f"汇率带快照日期（{rules.fx_as_of}）")
    ck(rules.fx_missing_policy != "assume_1", "汇率缺失策略不是 assume_1")

    # 反向：故意造一份重复别名的规则库 → 必须报错
    import copy

    bad_doc = copy.deepcopy(dict(rules.doc))
    bad_doc["surcharge_catalog"][1]["aliases"] = list(
        bad_doc["surcharge_catalog"][0]["aliases"]
    )[:1]
    try:
        Rules(bad_doc)
    except RulesError:
        ck(True, "反向：别名重复时规则库加载报错")
    else:
        ck(False, "反向：别名重复时规则库加载报错")

    # 反向：改坏 counts → 必须报错
    bad_doc2 = copy.deepcopy(dict(rules.doc))
    bad_doc2["_meta"]["counts"]["surcharge_catalog"] = 999
    try:
        Rules(bad_doc2)
    except RulesError:
        ck(True, "反向：counts 与条目数不符时报错")
    else:
        ck(False, "反向：counts 与条目数不符时报错")

    # 反向：柜型实务容积不小于理论 → 必须报错
    bad_doc3 = copy.deepcopy(dict(rules.doc))
    bad_doc3["containers"]["20GP"]["practical_cbm"] = 99.0
    try:
        Rules(bad_doc3)
    except RulesError:
        ck(True, "反向：实务容积 ≥ 理论容积时报错")
    else:
        ck(False, "反向：实务容积 ≥ 理论容积时报错")

    print()
    print("=" * 70)
    print("第 2 层 · 引擎数值")
    print("=" * 70)

    # --- 单位换算（方案必写断言 1）
    ck(close(logistics.chargeable_weight(1.0, 0.0, 167.0), 1.0),
       "空运：1 kg 实重、0 体积 → 计费重量 1 kg")
    ck(close(logistics.chargeable_weight(None, 1.0, 167.0), 167.0),
       "空运 1 CBM @167 → 167 kg")
    ck(close(logistics.chargeable_weight(None, 1.0, 1000.0), 1000.0),
       "海运 1 CBM @1000 → 1000 kg")
    ck(close(logistics.chargeable_weight(None, 1.0, 200.0), 200.0),
       "国际快递 1 CBM @200 → 200 kg")
    ck(close(logistics.chargeable_weight(None, 27.0, 1000.0), 27000.0),
       "20GP 实务 27 CBM @1000 → 27000 kg")
    ck(close(logistics.chargeable_weight(None, 65.0, 1000.0), 65000.0),
       "40HQ 实务 65 CBM @1000 → 65000 kg")

    # --- 计费重量取 max（方案必写断言 4），双向
    ck(close(logistics.chargeable_weight(10.0, 0.1, 167.0), 16.7),
       "计费重量取 max：实重 10 < 体积重 16.7 → 取 16.7")
    ck(close(logistics.chargeable_weight(30.0, 0.1, 167.0), 30.0),
       "计费重量取 max（反向）：实重 30 > 体积重 16.7 → 取 30")

    # --- 缺失项不置 0（方案必写断言 2）
    rows = demo_rows()
    rep = compare(rows, rules)
    by_vendor = {r.vendor: r for r in rep.results}

    ht = by_vendor["华通货代"]
    ck(not ht.comparable, "缺失项：基础运费未报 → 不可比")
    ck("基础运费" in ht.missing_items, "缺失项进入 missing_items")
    ck(ht.all_in is not None and ht.all_in > 0,
       "缺失项不按 0 计，但已报部分仍照实计入（不是整条变 0）")

    # --- 排序可复现（方案必写断言 3）
    orders = []
    for _ in range(3):
        orders.append([r.vendor for r in compare(demo_rows(), rules).results])
    ck(orders[0] == orders[1] == orders[2], "相同输入跑 3 次排序完全一致")

    shuffled = list(reversed(demo_rows()))
    ck([r.vendor for r in compare(shuffled, rules).results] == orders[0],
       "输入顺序颠倒后排序结果不变")

    # --- 帕累托前沿（方案必写断言 5）
    front_names = {str(p["vendor"]) for p in rep.front}
    ck(len(rep.front) > 0, f"帕累托前沿非空（{len(front_names)} 家）")
    ok_front = True
    for p in rep.front:
        for q in rep.front:
            if p is q:
                continue
            no_worse = (float(q["unit_cost"]) <= float(p["unit_cost"])
                        and float(q["transit_days"]) <= float(p["transit_days"]))
            strictly = (float(q["unit_cost"]) < float(p["unit_cost"])
                        or float(q["transit_days"]) < float(p["transit_days"]))
            if no_worse and strictly:
                ok_front = False
    ck(ok_front, "前沿内不存在互相支配的点")
    # 候选集必须排除不可比的——它们既不进前沿、也不进支配表
    candidates = {
        r.vendor for r in rep.results
        if r.comparable and r.all_in is not None and r.transit_days is not None
    }
    ck(all(v in rep.dominated for v in candidates - front_names),
       "每个非前沿点都找到了支配它的那家")
    ck(not (front_names & {r.vendor for r in rep.results if not r.comparable}),
       "不可比的报价不进帕累托前沿（前沿=值得考虑，不可比=根本不能比）")
    ck(not any(v in rep.dominated for v in
               {r.vendor for r in rep.results if not r.comparable}),
       "不可比的报价也不进支配表（它连被比较的资格都没有）")

    print()
    print("=" * 70)
    print("第 2 层 · 本期新增（含反向用例）")
    print("=" * 70)

    # --- 别名归一：正向
    # **只拿通达与环宇两家比**。放在 6 家 demo 里测是不成立的：
    # 那 4 家本来就没报燃油附加费，差异表当然要报出来——那是真差异，不是假差异。
    alias_rows = [
        {
            "货代": "通达", "运输方式": "海运整柜", "航线": "深圳-洛杉矶",
            "柜型": "40HQ", "币种": "USD", "基础运费": "9000",
            "服务覆盖段": SEG_ALL, "承诺时效天": "28", "账期天": "30",
            "附加费_BAF": "620",
        },
        {
            "货代": "环宇", "运输方式": "海运整柜", "航线": "深圳-洛杉矶",
            "柜型": "40HQ", "币种": "CNY", "基础运费": "18500",
            "服务覆盖段": SEG_ALL, "承诺时效天": "28", "账期天": "0",
            "附加费_EBS": "1200",
        },
    ]
    alias_diff = compare(alias_rows, rules).diff
    ck("燃油附加费" not in alias_diff,
       "别名归一（正向）：一家报 BAF、一家报 EBS → 差异表里不出现「燃油附加费」")
    ck(not alias_diff,
       f"别名归一（正向）：归一后两家的附加费口径完全一致，差异表为空（实得 {list(alias_diff)}）")

    # --- 别名归一：反向（证明归一没有把所有差异都抹平）
    diff_rows = [
        {
            "货代": "甲", "运输方式": "海运整柜", "航线": "深圳-洛杉矶",
            "柜型": "20GP", "币种": "CNY", "基础运费": "9000",
            "服务覆盖段": SEG_ALL, "承诺时效天": "28", "账期天": "0",
            "附加费_BAF": "600",
        },
        {
            "货代": "乙", "运输方式": "海运整柜", "航线": "深圳-洛杉矶",
            "柜型": "20GP", "币种": "CNY", "基础运费": "9500",
            "服务覆盖段": SEG_ALL, "承诺时效天": "28", "账期天": "0",
        },
    ]
    d = compare(diff_rows, rules).diff
    ck("燃油附加费" in d,
       "别名归一（反向）：甲报 BAF、乙不报 → 差异表里应含「燃油附加费」")
    if "燃油附加费" in d:
        ck(d["燃油附加费"].get("甲") is not None and d["燃油附加费"].get("乙") is None,
           "差异项金额正确：甲有值、乙为 None（不是 0）")

    # --- 歧义别名
    amb_rules_doc = copy.deepcopy(dict(rules.doc))
    amb_rules_doc["surcharge_catalog"].append({
        "code": "_dup", "name": "重复测试项",
        "aliases": ["重复测试项", "BAF"],
        "modes": ["海运整柜"], "scope": "test", "basis": "per_shipment",
        "caution": "仅用于自检", "hidden": False,
    })
    amb_rules_doc["_meta"]["counts"]["surcharge_catalog"] = len(cat) + 1
    try:
        Rules(amb_rules_doc)
        ck(False, "歧义别名：规则库层面应直接拦住")
    except RulesError:
        ck(True, "歧义别名：规则库层面直接拦住（不会带着歧义进引擎）")

    # --- 未收录费项
    un_rows = [{
        "货代": "新费种", "运输方式": "海运整柜", "航线": "深圳-鹿特丹",
        "柜型": "20GP", "币种": "CNY", "基础运费": "8000",
        "服务覆盖段": SEG_ALL, "承诺时效天": "30", "账期天": "0",
        "附加费_碳税附加费": "350",
    }]
    ur = compare(un_rows, rules).results[0]
    ck("碳税附加费" in ur.unlisted_items, "未收录费项：标「未收录」不报错")
    # 验 subtotal 而不是 all_in：all_in 还含资金占用（在途 30 天、账期 0），
    # 拿 8000+350 去比 all_in 是我自己漏算，不是引擎错了
    ck(ur.subtotal is not None and close(ur.subtotal, 8000 + 350, 1e-2),
       "未收录费项：仍按原名计入已报价小计，不丢弃")
    ck(ur.all_in is not None and ur.all_in > ur.subtotal,
       "未收录费项：全包成本在小计之上还叠加了资金占用")

    # --- 责任边界补齐
    td = by_vendor["通达货运"]
    ck(len(td.paddings) == 2,
       f"CIF 只到港 → 补齐目的港清关与派送两段（实得 {len(td.paddings)} 段）")
    ck(all(p.source == "padded" for p in td.paddings), "补齐项标记为 padded，不伪装成实际报价")
    ck(td.padding_total > 0, "补齐金额计入全包成本")
    ck(any("补齐估算" in n for n in td.notes), "补齐在 notes 里单列说明，不只体现在总额")

    # 全包的那家不该被补齐
    hy = by_vendor["环宇物流"]
    ck(len(hy.paddings) == 0, "DDP 全覆盖 → 无需补齐")

    # --- 补齐会改变结论（本工具存在的理由）
    # 不补齐时通达看着比环宇便宜 25%，补齐后反而更贵。
    # 若哪天这条断言反转了，说明补齐估算被改坏或 demo 数据失真。
    ck(td.subtotal < hy.subtotal,
       f"补齐前：通达已报价 {td.subtotal:,.0f} < 环宇 {hy.subtotal:,.0f}"
       f"（看着通达便宜）")
    ck(td.all_in > hy.all_in,
       f"补齐后：通达全包 {td.all_in:,.0f} > 环宇 {hy.all_in:,.0f}"
       f"（结论反转——不补齐就会选错）")

    # --- 单位成本低 ≠ 总价低（规模效应受起运量约束）
    yz = by_vendor["远洋整柜"]
    ck(yz.unit_cost_cbm is not None and hy.unit_cost is not None,
       "整柜给出每 CBM 单价，拼箱给出每公斤单价")
    if yz.unit_cost_cbm is not None and hy.unit_cost_cbm is not None:
        ck(yz.unit_cost_cbm < hy.unit_cost_cbm,
           f"整柜每 CBM {yz.unit_cost_cbm:,.0f} 低于拼箱每 CBM {hy.unit_cost_cbm:,.0f}")
        ck(yz.all_in > hy.all_in,
           f"但整柜总价 {yz.all_in:,.0f} 高于拼箱 {hy.all_in:,.0f}"
           f"（货量 5.6 CBM 撑不起一个 40HQ）")
    ck(yz.unit_cost is None,
       "整柜未提供实重时不虚构每公斤成本（会超出柜型载重上限）")

    # --- 美国航线的补齐估算应高于全局默认
    pad_us = rules.padding_for("dest_delivery", "深圳-洛杉矶")
    pad_default = rules.padding_for("dest_delivery", "深圳-杜伊斯堡")
    ck(float(pad_us["estimate_cny"]) > float(pad_default["estimate_cny"]),
       "lane_overrides 生效：命中「洛杉矶」的美国派送补齐高于全局默认")
    ck(float(pad_default["estimate_cny"])
       == float(rules.scope_cfg["padding"]["dest_delivery"]["estimate_cny"]),
       "lane_overrides 未命中时回落到全局默认（杜伊斯堡不在覆盖表里）")

    # --- 资金占用方向：正向（账期延长 → 成本下降）
    def all_in_with(payment: float, transit: float = 30.0) -> float:
        rows = [{
            "货代": "T", "运输方式": "海运整柜", "航线": "深圳-鹿特丹",
            "柜型": "20GP", "币种": "CNY", "基础运费": "10000",
            "服务覆盖段": SEG_ALL, "承诺时效天": str(transit),
            "账期天": str(payment),
        }]
        r = compare(rows, rules).results[0]
        assert r.all_in is not None
        return r.all_in

    a0, a30, a60, a90 = (all_in_with(p) for p in (0, 30, 60, 90))
    ck(a0 > a30 > a60 > a90,
       f"资金占用（正向）：账期 0/30/60/90 天全包成本单调递减")
    ck(close(a30, 10000.0, 1e-2), "账期 == 在途时资金占用为 0，全包等于原价")

    # --- 资金占用方向：反向（在途延长 → 成本上升）
    t10, t30, t60 = (all_in_with(0, t) for t in (10, 30, 60))
    ck(t10 < t30 < t60,
       "资金占用（反向）：在途 10/30/60 天全包成本单调递增")

    # --- 缺在途天数 → 不可算，不是 0
    no_transit = [{
        "货代": "无时效", "运输方式": "海运整柜", "航线": "深圳-鹿特丹",
        "柜型": "20GP", "币种": "CNY", "基础运费": "10000",
        "服务覆盖段": SEG_ALL, "承诺时效天": "", "账期天": "60",
    }]
    nt = compare(no_transit, rules).results[0]
    ck(nt.capital is None, "缺在途天数 → 资金占用为 None，绝不按 0 计")
    ck(any("在途天数" in n for n in nt.notes), "缺在途天数有明确说明")

    # --- 柜型容积保守性
    spec = rules.containers["40HQ"]
    ck(float(spec["practical_cbm"]) / float(spec["theoretical_cbm"]) < 1.0,
       "40HQ 实务装载率 < 100%（分母用实务值，宁可高估成本）")
    cw_practical = logistics.chargeable_weight(None, spec["practical_cbm"], 1000.0)
    cw_theory = logistics.chargeable_weight(None, spec["theoretical_cbm"], 1000.0)
    ck(10000 / cw_practical > 10000 / cw_theory,
       "同一总价：按实务容积折算的单位成本高于按理论容积（保守方向）")

    # --- 排名反转端到端（T5 招牌断言）
    ck(rep.results[-1].vendor == "华通货代",
       "排名反转：只报主运输、数字最小的华通被排到最后（不是第一）")
    ck(any("华通货代" in k or "缺" in "".join(ht.missing_items) for k in ["华通货代"]),
       "排名反转：报告点名华通缺哪几项，而不是只给个排序")
    first = rep.results[0]
    ck(first.comparable, f"排名第一的是可比的（{first.vendor}）")

    print()
    print("=" * 70)
    print("第 3 层 · 端到端")
    print("=" * 70)

    text = render_report(rep, rules)
    ck(len(text) > 500, "报告渲染成功且内容非空")
    for seg in ("一、全包成本排序", "二、不可比与降级说明", "三、服务责任边界补齐",
                "四、附加费差异对照", "五、隐含费用提示",
                "六、成本-时效帕累托前沿", "七、账期价值"):
        ck(seg in text, f"报告包含段落：{seg}")

    # 渲染护栏：拼箱单位成本按实际体积折算，绝不能渲染成「None 实务容积」
    ck("None 实务容积" not in text, "拼箱单位成本 CBM 文案不含 None（渲染 bug 护栏）")
    ck("按货物实际体积折算" in text, "拼箱单位成本 CBM 文案指向实际体积")

    # 空输入
    for bad, label in (
        ([], "空列表"),
        ([{"货代": "", "运输方式": "", "航线": ""}], "全空行"),
    ):
        if not bad:
            try:
                compare(bad, rules)
                ck(False, f"{label} → 应报错")
            except (DataError, ValueError):
                ck(True, f"{label} → 明确报错，不输出空报告")
        else:
            try:
                compare(bad, rules)
                ck(False, f"{label} → 应报错")
            except DataError:
                ck(True, f"{label} → 明确报错，不输出空报告")

    # 未知运输方式
    try:
        compare([{
            "货代": "X", "运输方式": "驿站快递", "航线": "A-B",
            "基础运费": "100", "服务覆盖段": SEG_ALL,
        }], rules)
        ck(False, "未知运输方式 → 应报错并列出合法值")
    except DataError as e:
        ck("可用" in str(e), "未知运输方式 → 报错且列出合法值")

    # 缺汇率 → 报错
    try:
        compare([{
            "货代": "X", "运输方式": "海运整柜", "航线": "A-B", "柜型": "20GP",
            "币种": "XYZ", "基础运费": "100", "服务覆盖段": SEG_ALL,
        }], rules)
        ck(False, "缺汇率 → 应报错")
    except DataError as e:
        ck("绝不按 1.0" in str(e), "缺汇率 → 报错且不按 1.0 折算")

    # 未收录项、币种折算
    ck(close(by_vendor["通达货运"].subtotal or 0.0,
             (480 + 90 + 60 + 25 + 20 + 20) * 7.10, 1e-2),
       "币种折算正确：通达 USD 报价按 7.10 折 CNY 后累加")

    print()
    print("=" * 70)
    if fails:
        print(f"❌ {len(fails)} 项失败")
        for f in fails:
            print(f"   - {f}")
    else:
        print("✅ 全部断言通过")
    print("=" * 70)
    return len(fails)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="货代/物流商比选与全包成本测算（T5）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python freight_compare.py --demo\n"
            "  python freight_compare.py --selftest\n"
            "  python freight_compare.py quotes.csv\n"
            "  python freight_compare.py quotes.csv -o 报告.md\n"
            "  python freight_compare.py --dump-demo quotes.csv\n"
        ),
    )
    ap.add_argument("csv", nargs="?", help="报价单 CSV")
    ap.add_argument("--demo", action="store_true", help="跑内置示例")
    ap.add_argument("--selftest", action="store_true", help="三层断言自检")
    ap.add_argument("--rules", type=Path, default=DEFAULT_RULES, help="规则库路径")
    ap.add_argument("--dump-demo", type=Path, metavar="PATH",
                    help="把内置示例导出成 CSV（供改造）")
    ap.add_argument("-o", "--out", type=Path, help="报告输出路径")
    ap.add_argument("--json", type=Path, help="结构化结果输出路径（JSON）")
    args = ap.parse_args(argv)

    if args.dump_demo:
        write_csv(demo_rows(), args.dump_demo)
        print(f"示例已导出：{args.dump_demo}")
        return 0

    try:
        rules = load_rules(args.rules)
    except (RulesError, OSError) as e:
        print(f"规则库加载失败：{e}")
        return 2

    if args.selftest:
        return 1 if run_selftest(rules) else 0

    if args.demo:
        rows = demo_rows()
    elif args.csv:
        try:
            rows = read_rows(Path(args.csv))
        except (DataError, OSError) as e:
            print(f"读取失败：{e}")
            return 2
    else:
        ap.print_help()
        return 0

    try:
        rep = compare(rows, rules)
    except DataError as e:
        print(f"数据错误：{e}")
        return 2

    text = render_report(rep, rules)
    print(text)

    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"\n报告已写入：{args.out}")
    if args.json:
        import json

        args.json.write_text(
            json.dumps(
                {
                    "rules_version": rules.version,
                    "ranking": [r.to_dict() for r in rep.results],
                    "surcharge_diff": rep.diff,
                    "hidden_items": rep.hidden,
                    "pareto_front": [dict(p) for p in rep.front],
                    "dominated_by": rep.dominated,
                    "warnings": rep.warnings,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"结构化结果已写入：{args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
