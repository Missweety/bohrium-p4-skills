#!/usr/bin/env python3
"""literature-table-clean —— 文献提取记录的清洗与标准化（题面 challenge-f4bca185）。

    python3 scripts/main.py <case_dir> <out_dir>

只做一件事：把「一批真实提取记录」端到端洗成可统计的数据表，同时交出
行级变更记录（带规则编号）与待人工确认清单。所有换算公式写进产物，
不确定的地方一律留空并进待确认清单，不猜。

依赖：Python 3.9+ 标准库。不联网。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

# ---------------------------------------------------------------- 规则库
# 有编号、有优先级、可单独停用（case.json 的 disable_rules）。
# 优先级数字小的先执行；同一 cell 上多条规则会各自留一条变更记录。
RULES = [
    {"id": "R-001", "priority": 10, "name": "unicode_normalize",
     "desc": "NFKC 归一（全角数字/全角句点/上标），统一负号、区间破折号，x10^n 折叠为 e 记数"},
    {"id": "R-002", "priority": 20, "name": "numeric_parse",
     "desc": "去千分位逗号，解析整数/小数/科学计数法；非数值文本不猜"},
    {"id": "R-003", "priority": 30, "name": "missing_marker",
     "desc": "空串 / - / — / NA / N.A. / n.r. / ND / 未报告 统一为 null，不插值"},
    {"id": "R-004", "priority": 40, "name": "unit_alias_fold",
     "desc": "单位写法折叠（mAh g-1 = mAh/g = mAh·g⁻¹；mA cm-2 = mA/cm2；wt.% = wt%）"},
    {"id": "R-005", "priority": 50, "name": "unit_prefix_convert",
     "desc": "数量级前缀与单位换算，写出因子与公式；量纲不符则拒绝换算"},
    {"id": "R-006", "priority": 55, "name": "unit_compound",
     "desc": "复合单位按量纲指数相乘/相除（mAh/g、mA/cm2、Wh/kg、S/cm）"},
    {"id": "R-007", "priority": 60, "name": "temperature_affine",
     "desc": "温度单位仿射换算（°C/°F/K），不是简单乘因子"},
    {"id": "R-008", "priority": 70, "name": "range_preserve",
     "desc": "区间值两端分别换算，保留区间，绝不取中点或单端代表"},
    {"id": "R-009", "priority": 75, "name": "uncertainty_preserve",
     "desc": "± 不确定度与主值同时换算，不丢失"},
    {"id": "R-010", "priority": 80, "name": "precision_round",
     "desc": "按字段精度四舍五入（ROUND_HALF_UP），原始文本保留在 raw"},
    {"id": "R-011", "priority": 5, "name": "field_map",
     "desc": "同义列名归一（比容量 / Capacity / specific_capacity -> capacity），未映射列单列"},
    {"id": "R-012", "priority": 90, "name": "dedupe",
     "desc": "按（物质键 + 清洗后值）判定重复记录，同源合并、异源只标记不合并"},
    {"id": "R-013", "priority": 95, "name": "conflict_detect",
     "desc": "同物质键同字段出现不同值 -> 冲突，进待确认，不自动择一"},
    {"id": "R-014", "priority": 97, "name": "range_check",
     "desc": "字段物理范围检查；越界值保留原值并进待确认"},
]
RULE_IDS = [r["id"] for r in RULES]

MISSING = {
    "", "-", "--", "—", "–", "n/a", "na", "n.a.", "nr", "n.r.", "nd", "none",
    "null", "nan", "未报告", "未测", "无数据", "/", "?", "??",
}

# 结构列，不作为「未映射字段」上报
STRUCT_KEYS = {"row_id", "source_id"}

# ---------------------------------------------------------------- 字符归一
_TRANS = {
    "−": "-", "–": "-", "—": "-", "﹣": "-", "－": "-", "‐": "-", "‑": "-",
    "∼": "~", "∶": ":", "／": "/", "·": "*", "⋅": "*", "∙": "*",
    "×": "*", "µ": "μ",
}
_EXP_RE = re.compile(r"(?<=\d)[xX*]10\^?([+-]?\d+)")


def norm_text(s: str) -> str:
    """R-001：把各种排版噪音折叠成 ASCII 可解析形态。"""
    t = unicodedata.normalize("NFKC", s or "")
    t = _EXP_RE.sub(lambda m: "e" + m.group(1), t)
    for k, v in _TRANS.items():
        t = t.replace(k, v)
    t = t.replace("\u00a0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()


# ---------------------------------------------------------------- 单位引擎
# 符号 -> (量纲指数 dict, 到 SI 基本单位的换算因子)
# 温度三类（k / °c / °f）单列，走仿射换算，不进因子表。
_UNITS = {
    "g": ({"M": 1}, Decimal(1)),
    "m": ({"L": 1}, Decimal(1)),
    "s": ({"T": 1}, Decimal(1)),
    "min": ({"T": 1}, Decimal(60)),
    "h": ({"T": 1}, Decimal(3600)),
    "a": ({"I": 1}, Decimal(1)),
    "v": ({"U": 1}, Decimal(1)),
    "w": ({"P": 1}, Decimal(1)),
    "j": ({"E": 1}, Decimal(1)),
    "wh": ({"E": 1}, Decimal(3600)),
    "ah": ({"Q": 1}, Decimal(3600)),
    "c": ({"Q": 1}, Decimal(1)),
    "pa": ({"PR": 1}, Decimal(1)),
    "bar": ({"PR": 1}, Decimal(100000)),
    "atm": ({"PR": 1}, Decimal(101325)),
    "l": ({"VOL": 1}, Decimal("0.001")),
    "mol": ({"N": 1}, Decimal(1)),
    "ev": ({"E": 1}, Decimal("1.602176634E-19")),
    "ohm": ({"R": 1}, Decimal(1)),
    "s_": ({"CND": 1}, Decimal(1)),  # 大写 S 表示西门子
    "%": ({}, Decimal("0.01")),
    "wt%": ({}, Decimal("0.01")),
    "at%": ({}, Decimal("0.01")),
}

_TEMP = {"k": "k", "°c": "c", "°f": "f"}

# 前缀：区分大小写。解析时先精确匹配整符号，再试前缀。
_PREFIX = [
    ("da", 1), ("y", -24), ("z", -21), ("a", -18), ("f", -15), ("p", -12),
    ("n", -9), ("μ", -6), ("u", -6), ("m", -3), ("c", -2), ("d", -1),
    ("h", 2), ("k", 3), ("M", 6), ("G", 9), ("T", 12), ("P", 15),
]

_TOK_RE = re.compile(r"^([a-zμ°%]+)([+-]?\d+)?$")


def parse_unit(text: str):
    """把单位串解析为 {dims, factor, temp, tokens, canonical}；解析不了返回 None。

    原则：解析不了就返回 None（上层进待确认清单），不做「差不多就当它是对的」。
    """
    if text is None:
        return None
    t = unicodedata.normalize("NFKC", str(text)).strip()
    if not t:
        return None
    for k, v in _TRANS.items():
        t = t.replace(k, v)
    # 空格是复合单位的乘号：mAh g-1 == mAh*g-1 == mAh/g
    t = re.sub(r"\s+", "*", t.replace("\u00a0", " "))
    t = t.replace("^", "")
    if t in ("", "-", "/"):
        return None

    # 温度：单独判，避免和复合单位混
    low = t.lower()
    if low in _TEMP:
        return {"dims": {"TH": 1}, "factor": Decimal(1), "temp": _TEMP[low],
                "tokens": [low], "canonical": low}

    tokens = []
    buf, sign = "", 1
    for ch in t:
        if ch in "*/":
            if buf:
                tokens.append((buf, sign))
            buf = ""
            sign = -1 if ch == "/" else 1
        else:
            buf += ch
    if buf:
        tokens.append((buf, sign))
    if not tokens:
        return None

    dims: dict = {}
    factor = Decimal(1)
    raw_tokens = []
    for tok, sg in tokens:
        m = _TOK_RE.match(tok.lower())
        if not m:
            return None
        base, exp = m.group(1), m.group(2)
        e = int(exp) if exp not in (None, "", "+", "-") else 1
        e *= sg
        resolved = _resolve_symbol(tok, base)
        if resolved is None:
            return None
        d, f = resolved
        for k, v in d.items():
            dims[k] = dims.get(k, 0) + v * e
        try:
            factor = factor * (f ** e)
        except (InvalidOperation, OverflowError):
            return None
        raw_tokens.append("%s^%d" % (base, e))

    dims = {k: v for k, v in dims.items() if v != 0}
    if not dims and factor == 1 and not raw_tokens:
        return None
    return {"dims": dims, "factor": factor, "temp": None,
            "tokens": raw_tokens, "canonical": _canonical(dims)}


def _resolve_symbol(tok: str, base: str):
    """先整符号匹配，再试前缀；返回 (dims, factor) 或 None。"""
    stem = re.sub(r"[+-]?\d+$", "", tok)
    if stem == "S":
        return _UNITS["s_"]
    if base in _UNITS:
        return _UNITS[base]
    for pfx, power in sorted(_PREFIX, key=lambda x: -len(x[0])):
        if stem.startswith(pfx) and len(stem) > len(pfx):
            symbol = stem[len(pfx):]
            rest = "s_" if symbol == "S" else symbol.lower()
            if rest in _UNITS:
                d, f = _UNITS[rest]
                try:
                    f2 = f * (Decimal(10) ** power)
                except InvalidOperation:
                    return None
                return (d, f2)
    return None


_DIM_ORDER = ["M", "L", "T", "I", "U", "P", "E", "Q", "TH", "PR", "VOL", "N", "R", "CND"]


def _canonical(dims: dict) -> str:
    parts = []
    for k in _DIM_ORDER:
        if dims.get(k):
            parts.append("%s%d" % (k, dims[k]))
    for k in sorted(dims):
        if k not in _DIM_ORDER and dims[k]:
            parts.append("%s%d" % (k, dims[k]))
    return " ".join(parts) if parts else "1"


def _to_kelvin(v: Decimal, t: str) -> Decimal:
    if t == "k":
        return v
    if t == "c":
        return v + Decimal("273.15")
    return (v - Decimal(32)) * Decimal(5) / Decimal(9) + Decimal("273.15")


def _from_kelvin(v: Decimal, t: str) -> Decimal:
    if t == "k":
        return v
    if t == "c":
        return v - Decimal("273.15")
    return (v - Decimal("273.15")) * Decimal(9) / Decimal(5) + Decimal(32)


def convert(v: Decimal, src: dict, tgt: dict):
    """返回 (换算后值, 公式因子, 规则id) ；不可换算时抛 ValueError(code)。"""
    if src["temp"] and tgt["temp"]:
        k = _to_kelvin(v, src["temp"])
        return _from_kelvin(k, tgt["temp"]), None, "R-007"
    if src["temp"] or tgt["temp"]:
        raise ValueError("unit_not_convertible")
    if src["dims"] != tgt["dims"]:
        raise ValueError("unit_dimension_mismatch")
    factor = src["factor"] / tgt["factor"]
    return v * factor, factor, "R-005"


# ---------------------------------------------------------------- 数值解析
NUMRE = re.compile(r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?")
RANGE_SEP = re.compile(r"^\s*(?:-|~|to|至|到)\s*$")


def _dec(tok: str):
    try:
        return Decimal(tok.replace(",", ""))
    except (InvalidOperation, AttributeError):
        return None


def _is_unit_exponent(s: str, m) -> bool:
    """单位里的指数（mAh g-1 / mA cm-2 / 10^-3）不是独立数值，不能当第二个读数。"""
    i = m.start()
    if i == 0:
        return False
    prev = s[i - 1]
    return prev.isalpha() or prev in "^_]}/·*"


def parse_cell(s: str) -> dict:
    """把一段 cell 文本解析成 {kind, nums, unit_text, span}。

    kind: single / range / value_pm / missing / text
    """
    hits = [m for m in NUMRE.finditer(s)
            if _dec(m.group(0)) is not None and not _is_unit_exponent(s, m)]
    if not hits:
        return {"kind": "text", "nums": [], "unit_text": s.strip()}
    if len(hits) == 2 and hits[0].end() == hits[1].start() and hits[1].group().startswith("-"):
        return {"kind": "range", "nums": [_dec(hits[0].group()), _dec(hits[1].group()[1:])],
                "unit_text": s[hits[1].end():].strip()}
    if len(hits) == 2:
        gap = s[hits[0].end():hits[1].start()]
        if RANGE_SEP.match(gap):
            return {"kind": "range", "nums": [_dec(hits[0].group(0)), _dec(hits[1].group(0))],
                    "unit_text": s[hits[1].end():].strip()}
        if re.fullmatch(r"\s*(?:±|\\pm)\s*", gap):
            return {"kind": "value_pm", "nums": [_dec(hits[0].group(0)), _dec(hits[1].group(0))],
                    "unit_text": s[hits[1].end():].strip()}
    head = s[:hits[0].start()].strip()
    unit_text = s[hits[0].end():].strip()
    if head and parse_unit(head) is not None and not parse_unit(unit_text):
        # 「mAh/g 计为 320」这种单位前置排版
        return {"kind": "single", "nums": [_dec(hits[0].group(0))], "unit_text": head,
                "unit_position": "before"}
    kind = "single" if len(hits) == 1 else "multi"
    return {"kind": kind, "nums": [_dec(h["group"] if isinstance(h, dict) else h.group(0))
                                   for h in hits[:1]] if hits else [],
            "unit_text": unit_text}


# ---------------------------------------------------------------- 清洗核心
def _q(v: Decimal, precision) -> Decimal:
    if precision is None:
        return v
    exp = Decimal(1).scaleb(-int(precision))
    return v.quantize(exp, rounding=ROUND_HALF_UP)


def _fmt(v: Decimal) -> str:
    s = format(v, "f")
    return s


class Cell:
    __slots__ = ("kind", "value", "low", "high", "unc", "unit", "raw", "extra", "exact")

    def __init__(self):
        self.kind = "missing"
        self.value = None
        self.low = None
        self.high = None
        self.unc = None
        self.unit = None
        self.raw = ""
        self.extra = {}
        self.exact = {}

    def to_json(self):
        d = {"kind": self.kind}
        if self.kind == "range":
            d["low"], d["high"] = self.low, self.high
        elif self.kind == "value_pm":
            d["value"], d["uncertainty"] = self.value, self.unc
        elif self.kind == "single":
            d["value"] = self.value
        d["unit"] = self.unit
        d["raw"] = self.raw
        d.update(self.extra)
        return d

    def key(self):
        """去重/冲突键只比较清洗后的科学值，不把原始排版差异当成不同值。"""
        d = self.to_json()
        d.pop("raw", None)
        d.pop("unit_source", None)
        d.update(self.exact)
        for field in ("value", "low", "high", "uncertainty"):
            if d.get(field) is not None:
                value = Decimal(str(d[field]))
                d[field] = format(value.normalize(), "f") if value else "0"
        return json.dumps(d, sort_keys=True, ensure_ascii=False)


def clean_cell(row_id: str, fname: str, raw_value, raw_unit, fcfg: dict, disabled: set):
    """返回 (Cell, changes, issues)。issues 为待确认项。"""
    ch, iss = [], []
    cell = Cell()

    def add(rule, before, after, formula, note):
        if rule in disabled:
            return
        ch.append({"row_id": row_id, "field": fname, "rule_id": rule,
                   "before": before, "after": after, "formula": formula, "note": note})

    def issue(code, detail, action):
        iss.append({"row_id": row_id, "field": fname, "code": code,
                    "detail": detail, "action": action})

    s0 = "" if raw_value is None else str(raw_value).strip()
    cell.raw = s0

    s = s0 if "R-001" in disabled else norm_text(s0)
    if s != s0:
        add("R-001", s0, s, "NFKC + 负号/乘号/空格归一", "统一字符形态后才能做数值与单位解析")

    if s == "" or s.lower() in MISSING:
        add("R-003", s0, "null", "缺失标记 -> null", "不插值、不补值")
        issue("missing_value", "原始值为缺失标记 %r" % s0, "回原文补数，或确认该指标本就没报告")
        cell.kind = "missing"
        return cell, ch, iss

    qualifier = re.match(r"^(?:≈|~|约为?|[<>]=?|[≤≥]|不超过|不少于|低于|高于|至少|至多|(?:at most|at least|less than|more than|approximately|about)\b)", s,re.I)
    if qualifier:
        cell.extra["qualifier"] = qualifier.group()
        s = s[qualifier.end():].lstrip()
    s = re.sub(r"\+\s*/\s*-", "±", s)
    s = re.sub(r"(?<=\d)\s+-(?=\d)", " - ", s)
    parsed = parse_cell(s)
    bad = None
    if parsed["kind"]=="value_pm" and parsed["nums"][1]<0:
        bad="negative_uncertainty"
    if parsed["kind"]=="range" and parsed["nums"][0]>parsed["nums"][1]:
        bad="reversed_interval"
    if bad:
        issue(bad,"invalid interval or uncertainty: "+s0,"回查原文，不自动交换端点或取绝对值")
        cell.kind="text"
        cell.extra["pending_reason"]=bad
        return cell,ch,iss
    if parsed["kind"] in ("text", "multi"):
        issue("value_not_numeric", "无法解析为单一数值/区间：%r" % s0,
              "确认这一列是否为数值列，或把数值与备注拆成两列")
        cell.kind = "text"
        cell.extra["text"] = s
        return cell, ch, iss

    unit_text = ("" if raw_unit is None else str(raw_unit).strip())
    def keep_original_values():
        cell.kind = parsed["kind"]
        vals = [_fmt(v) for v in parsed["nums"]]
        if cell.kind == "range":
            cell.low, cell.high = vals
        elif cell.kind == "value_pm":
            cell.value, cell.unc = vals
        else:
            cell.value = vals[0]

    cell_unit_from_column = False
    if unit_text:
        unit_text = norm_text(unit_text) if "R-001" not in disabled else unit_text
        cell_unit_from_column = True
        tail = parsed["unit_text"]
        if tail:
            pu_tail, pu_col = parse_unit(tail), parse_unit(unit_text)
            if not pu_tail or not pu_col or any(pu_tail[k] != pu_col[k] for k in ("dims", "factor", "temp")):
                issue("unit_conflict_between_columns",
                      "无法确认值内单位 %r 与单位列 %r 等价" % (tail, unit_text),
                      "保留原始值及两处单位，待核实后再换算")
                keep_original_values()
                cell.extra.update(inline_unit=tail, column_unit=unit_text)
                return cell, ch, iss
    else:
        unit_text = parsed["unit_text"]

    tgt = fcfg.get("_target_unit")  # parse_unit 结果
    precision = fcfg.get("precision")

    def one(v: Decimal, src_u):
        """换算单个数值；返回 (Decimal, 公式说明) 或抛 ValueError。"""
        if src_u is None or tgt is None:
            return v, None
        out, factor, rule = convert(v, src_u, tgt)
        if factor is None:
            return out, "%s/%s (%s->%s 仿射)" % (_fmt(v), _fmt(out),
                                                src_u.get("canonical"), tgt.get("canonical"))
        return out, "%s × %s = %s" % (_fmt(v), _fmt(factor), _fmt(_q(out, precision)))

    src_u = parse_unit(unit_text) if unit_text else None
    if unit_text and src_u is None:
        issue("unit_unresolved", "单位无法解析：%r" % unit_text,
              "补一条等价写法（见 references/rules.md 单位表）或核对原文排版")
        cell.kind = parsed["kind"]
        cell.unit = None
        cell.extra["unresolved_unit"] = unit_text
        keep_original_values()
        return cell, ch, iss
    if not unit_text:
        if tgt is not None:
            issue("unit_absent", "值为 %r 但没有任何单位" % s0,
                  "回原文补单位；本次不做单位假设")
            keep_original_values()
            cell.extra["unit_assumed"] = False
            return cell, ch, iss
    if src_u is not None and tgt is None:
        # 字段没声明目标单位：只规范写法，不换算
        cell.unit = unit_text

    try:
        if parsed["kind"] == "range":
            lo, f1 = one(parsed["nums"][0], src_u)
            hi, f2 = one(parsed["nums"][1], src_u)
            if src_u is None and not fcfg.get("range"):
                cell.kind = "range"
                cell.low, cell.high = _fmt(lo), _fmt(hi)
                cell.unit = None if tgt is None else fcfg.get("unit")
                if ch or True:
                    add("R-008", s0, "[%s, %s]" % (_fmt(lo), _fmt(hi)),
                        "区间两端各自处理，保留区间", "不取中点、不取单端代表整个区间")
                return cell, ch, iss
            cell.kind = "range"
            cell.exact = {"low":lo, "high":hi}
            cell.low, cell.high = _fmt(_q(lo, precision)), _fmt(_q(hi, precision))
            cell.unit = fcfg.get("unit") if tgt else unit_text
            add("R-008", s0, "[%s, %s]" % (cell.low, cell.high),
                "%s ； %s" % (f1, f2), "区间两端分别换算，未折叠")
        elif parsed["kind"] == "value_pm":
            v, f1 = one(parsed["nums"][0], src_u)
            if src_u and tgt and src_u["temp"] and tgt["temp"]:
                # Temperature differences have a scale factor but no zero-point shift.
                u = parsed["nums"][1]
                if src_u["temp"] != tgt["temp"]:
                    if src_u["temp"] == "f":
                        u = u * 5 / 9
                    if tgt["temp"] == "f":
                        u = u * 9 / 5
                f2 = "温差只换算比例，结果 " + _fmt(u)
            else:
                u, f2 = one(parsed["nums"][1], src_u)
            cell.kind = "value_pm"
            cell.exact = {"value":v, "uncertainty":u}
            cell.value, cell.unc = _fmt(_q(v, precision)), _fmt(_q(u, precision))
            cell.unit = fcfg.get("unit") if tgt is not None else (unit_text or None)
            add("R-009", s0, "%s ± %s" % (cell.value, cell.unc),
                "%s ； 不确定度 %s" % (f1, f2), "主值与不确定度同步换算")
        else:
            v, f1 = one(parsed["nums"][0], src_u)
            cell.kind = "single"
            cell.exact = {"value":v}
            cell.value = _fmt(_q(v, precision))
            cell.unit = fcfg.get("unit") if tgt is not None else (unit_text or None)
            if f1 is not None and src_u is not None and tgt is not None:
                if src_u["canonical"] != tgt["canonical"] or src_u["factor"] != tgt["factor"]:
                    add("R-006" if len(src_u["tokens"]) > 1 or len(tgt["tokens"]) > 1 else "R-005",
                        s0, "%s %s" % (cell.value, cell.unit), f1,
                        "复合单位按量纲指数换算" if len(src_u["tokens"]) > 1 or len(tgt["tokens"]) > 1
                        else "数量级前缀换算")
                elif unit_text != fcfg.get("unit"):
                    add("R-004", s0, "%s %s" % (cell.value, cell.unit),
                        "%s -> %s（等价写法）" % (unit_text, fcfg.get("unit")),
                        "同一单位的另一种写法，只折叠不改值")
    except ValueError as e:
        issue("unit_not_convertible" if str(e) == "unit_not_convertible"
              else "unit_dimension_mismatch",
              "单位 %r 与字段目标单位 %r 无法换算（%s）" % (unit_text, fcfg.get("unit"), e),
              "人工确认单位或改目标单位；本次值不做换算")
        cell.kind = parsed["kind"]
        cell.unit = unit_text or None
        keep_original_values()
        return cell, ch, iss

    if cell_unit_from_column and parsed["unit_text"]:
        cell.extra["unit_source"] = "column"
    # 精度变更记录
    if precision is not None:
        raw_nums = " | ".join(_fmt(n) for n in parsed["nums"])
        after = cell.value if cell.kind == "single" else (
            "[%s, %s]" % (cell.low, cell.high) if cell.kind == "range"
            else "%s ± %s" % (cell.value, cell.unc))
        if _fmt(parsed["nums"][0]) != (cell.value or ""):
            add("R-010", raw_nums, after,
                "quantize(%d, ROUND_HALF_UP)" % int(precision),
                "统一到字段精度，原始文本见 raw")

    # 范围检查
    rng = fcfg.get("range")
    if rng and cell.extra.get("qualifier"):
        issue("qualified_measurement","存在近似或界限，不能将阈值作为精确实测值","按原文限定词核实范围及统计处理")
    elif rng and cell.kind in ("range","value_pm"):
        low,high=map(lambda x:Decimal(str(x)),rng)
        if cell.kind=="range":
            left=cell.exact.get("low",Decimal(cell.low));right=cell.exact.get("high",Decimal(cell.high))
        else:
            center=cell.exact.get("value",Decimal(cell.value));spread=cell.exact.get("uncertainty",Decimal(cell.unc))
            left,right=center-spread,center+spread
        if left<low or right>high:
            issue("interval_crosses_bounds" if cell.kind=="range" else "uncertainty_crosses_bounds",f"换算后区间 [{left}, {right}] 超出 [{low}, {high}]","保留原值，核对区间含义和单位，不裁剪或推断置信水平")
    elif rng and cell.kind == "single" and cell.value is not None:
        try:
            v = cell.exact.get("value", Decimal(cell.value))
        except InvalidOperation:
            v = None
        if v is not None and not (Decimal(str(rng[0])) <= v <= Decimal(str(rng[1]))):
            iss.append({"row_id": row_id, "field": fname, "code": "out_of_range",
                        "detail": "值 %s %s 超出字段物理范围 [%s, %s]"
                                  % (str(v), cell.unit, rng[0], rng[1]),
                        "action": "回原文核对数量级/小数点；本次保留原值不进统计表之外的处理"})
    return cell, ch, iss


# ---------------------------------------------------------------- 输入校验
def validate(doc):
    """返回 (missing_keys, invalid_keys)。缺键/不合规 -> status=blocked。"""
    missing, invalid = [], []
    if not isinstance(doc, dict):
        return ["case.json 根对象"], ["case.json 顶层必须是 JSON 对象"]
    if not isinstance(doc.get("case_id"), str) or not doc.get("case_id", "").strip():
        missing.append("case_id")
    fields = doc.get("fields")
    if fields is None:
        missing.append("fields")
    elif not isinstance(fields, list) or not fields:
        invalid.append("fields: 必须是非空数组")
    else:
        for i, f in enumerate(fields):
            if not isinstance(f, dict):
                invalid.append("fields[%d]: 必须是对象" % i)
                continue
            for k in ("name", "value_from"):
                if not isinstance(f.get(k), str) or not f.get(k, "").strip():
                    missing.append("fields[%d].%s" % (i, k))
            u = f.get("unit")
            if u is not None and parse_unit(u) is None:
                invalid.append("fields[%d].unit=%r: 无法解析为可换算单位" % (i, u))
            rng = f.get("range")
            if rng is not None:
                ok = (isinstance(rng, list) and len(rng) == 2
                      and all(isinstance(x, (int, float)) for x in rng))
                if not ok:
                    invalid.append("fields[%d].range: 必须是 [min, max] 数字对" % i)
                elif rng[0] > rng[1]:
                    invalid.append("fields[%d].range: 下限大于上限" % i)
            pr = f.get("precision")
            if pr is not None and (not isinstance(pr, int) or pr < 0 or pr > 12):
                invalid.append("fields[%d].precision: 必须是 0..12 的整数" % i)
    rows = doc.get("rows")
    if rows is None:
        missing.append("rows")
    elif not isinstance(rows, list) or not rows:
        invalid.append("rows: 必须是非空数组")
    else:
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                invalid.append("rows[%d]: 必须是对象" % i)
                continue
            for k in ("row_id", "source_id"):
                if not isinstance(r.get(k), str) or not r.get(k, "").strip():
                    missing.append("rows[%d].%s" % (i, k))
    fm = doc.get("field_map")
    if fm is not None and not isinstance(fm, dict):
        invalid.append("field_map: 必须是 {原始列名: 规范字段名}")
    dis = doc.get("disable_rules")
    if dis is not None:
        if not isinstance(dis, list):
            invalid.append("disable_rules: 必须是数组")
        else:
            for x in dis:
                if x not in RULE_IDS:
                    invalid.append("disable_rules: 未知规则编号 %r" % x)
    return missing, invalid


# ---------------------------------------------------------------- 产物
def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")


def blocked(out_dir, case_id, missing, invalid, detail, code=None):
    """拒绝态：必须写出 reason.code + 缺哪个键（missing_keys / invalid_keys）。"""
    if not code:
        code = "field_spec_invalid" if invalid else (
            "input_keys_missing" if missing else "input_rejected")
    os.makedirs(out_dir, exist_ok=True)
    res = {
        "case_id": case_id,
        "status": "blocked",
        "reason": {"code": code, "detail": detail},
        "missing_keys": missing,
        "invalid_keys": invalid,
        "detail": detail,
        "outputs": [],
        "summary": {"rows_in": 0, "rows_out": 0, "changes": 0, "pending": 0},
        "issues": [{"code": code, "detail": detail,
                    "missing_keys": missing, "invalid_keys": invalid}],
    }
    write_json(os.path.join(out_dir, "result.json"), res)
    print(json.dumps({"status": "blocked", "case_id": case_id, "reason": code,
                      "missing_keys": missing, "invalid_keys": invalid,
                      "out_dir": out_dir}, ensure_ascii=False))
    return 2


def run(case_dir, out_dir):
    if not os.path.isdir(case_dir):
        return blocked(out_dir, None, ["case_dir"], [],
                       "案例目录不存在：%s" % case_dir, code="case_dir_missing")
    case_path = os.path.join(case_dir, "case.json")
    if not os.path.isfile(case_path):
        return blocked(out_dir, None, ["case.json"], [],
                       "案例目录下没有 case.json", code="case_json_missing")
    try:
        with open(case_path, encoding="utf-8-sig") as f:
            doc = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return blocked(out_dir, None, [], ["case.json"],
                       "case.json 解析失败：%s" % e, code="case_json_unparsable")

    missing, invalid = validate(doc)
    if missing or invalid:
        cid = doc.get("case_id") if isinstance(doc, dict) else None
        return blocked(out_dir, cid, missing, invalid, "输入不合规，未产生清洗结论")

    case_id = doc["case_id"]
    field_map = doc.get("field_map") or {}
    disabled = set(doc.get("disable_rules") or [])
    key_fields = [k for k in (doc.get("key_fields") or []) if isinstance(k, str)]
    fields = []
    for f in doc["fields"]:
        f2 = dict(f)
        f2["_target_unit"] = parse_unit(f["unit"]) if f.get("unit") else None
        fields.append(f2)

    # R-011 字段映射
    changes, issues = [], []
    canon_rows = []
    collisions = []
    collision_fields = []
    for r in doc["rows"]:
        conflicted = set()
        c = {}
        seen = {}
        for k, v in r.items():
            ck = field_map.get(k, k) if "R-011" not in disabled else k
            if ck in seen and seen[ck] != v:
                conflicted.add(ck)
                collisions.append({"row_id": r.get("row_id"), "field": ck,
                                   "detail": "列 %r 与另一列映射到同一字段且值不同" % k})
            seen[ck] = v
            c[ck] = v
        canon_rows.append(c)
        collision_fields.append(conflicted)
    for col in collisions:
        issues.append({"row_id": col["row_id"], "field": col["field"],
                       "code": "field_map_collision", "detail": col["detail"],
                       "action": "改 field_map，让每个规范字段只由一列提供"})
    changed_cols = 0
    for r_raw, r_can in zip(doc["rows"], canon_rows):
        for k in r_raw:
            ck = field_map.get(k, k) if "R-011" not in disabled else k
            if ck != k:
                changed_cols += 1
                if "R-011" not in disabled and len(changes) < 400:
                    changes.append({"row_id": r_raw.get("row_id"), "field": ck,
                                    "rule_id": "R-011", "before": k, "after": ck,
                                    "formula": "field_map[%r] = %r" % (k, ck),
                                    "note": "同义列名归一"})

    # 目标列存在性：所有行都没有该列 -> blocked
    absent = []
    for f in fields:
        for col_key in ("value_from", "unit_from"):
            col = f.get(col_key)
            if not col:
                continue
            if not any(col in r for r in canon_rows):
                absent.append("fields[%r].%s=%r" % (f["name"], col_key, col))
    if absent:
        return blocked(out_dir, case_id, absent, [],
                       "目标列在 rows 中一列都找不到，无法清洗",
                       code="target_column_absent")

    # 逐行清洗
    cleaned = []
    for r_can, conflicts in zip(canon_rows, collision_fields):
        rid = r_can.get("row_id")
        out = {"row_id": rid, "source_id": r_can.get("source_id"), "_cells": {}}
        for k in key_fields:
            out[k] = r_can.get(k)
        for f in fields:
            col = f["value_from"]
            if col in conflicts or f.get("unit_from") in conflicts:
                cell = Cell()
                cell.extra["pending_reason"] = "field_map_collision"
                out[f["name"]] = cell.to_json()
                continue
            if col not in r_can:
                issues.append({"row_id": rid, "field": f["name"], "code": "field_column_absent_in_row",
                               "detail": "该行没有列 %r" % col,
                               "action": "确认是抽取遗漏还是该文献未报告"})
                cell = Cell()
                cell.kind = "missing"
                out[f["name"]] = cell.to_json()
                continue
            raw_unit = None
            if f.get("unit_from"):
                raw_unit = r_can.get(f["unit_from"])
            cell, ch, iss = clean_cell(rid, f["name"], r_can[col], raw_unit, f, disabled)
            out[f["name"]] = cell.to_json()
            changes.extend(ch)
            issues.extend(iss)
            out["_cells"][f["name"]] = cell
        cleaned.append(out)

    # 未映射字段（R-011）
    used = set()
    for f in fields:
        used.add(f["value_from"])
        if f.get("unit_from"):
            used.add(f["unit_from"])
    used |= STRUCT_KEYS | set(key_fields)
    unmapped = []
    for r_can in canon_rows:
        for k in r_can:
            if k not in used and k not in unmapped:
                unmapped.append(k)

    # R-012 去重
    dedupe_on = doc.get("dedupe_on") or [f["name"] for f in fields]
    def unidentified(v):
        return v is None or isinstance(v,(list,dict,bool)) or str(v).strip().casefold() in {"","n/a","unknown","null","未提供","未知","--","-"}
    groups = {}
    unsafe={(str(i["row_id"]),i["field"]) for i in issues if i["code"] in {"unit_unresolved","unit_conflict_between_columns","unit_not_convertible","unit_dimension_mismatch","unit_absent","negative_uncertainty","reversed_interval"}}
    merged = 0
    dedupe_skipped = 0
    for row in cleaned:
        cells = row["_cells"]
        key_parts = [json.dumps(row.get(k), ensure_ascii=False, sort_keys=True) for k in key_fields]
        missing_any = any(unidentified(row.get(k)) for k in key_fields)
        if missing_any:
            issues.append({"row_id":row["row_id"], "field":",".join(key_fields), "code":"incomplete_identity",
                           "detail":"分组字段不全，已跳过去重和组内比较", "action":"核对来源中的材料与条件标识"})
        for fname in dedupe_on:
            c = cells.get(fname)
            if (str(row["row_id"]),fname) in unsafe or c is None or c.kind in ("missing", "text"):
                missing_any = True
                break
            key_parts.append(c.key())
        if missing_any:
            dedupe_skipped += 1
            continue
        if unidentified(row.get("source_id")):
            issues.append({"row_id":row["row_id"],"field":"source_id","code":"incomplete_identity",
                           "detail":"来源标识缺失或为占位符，已保留原行","action":"核实来源后再去重"})
            dedupe_skipped += 1
            continue
        key = tuple(key_parts)
        if key not in groups:
            groups[key] = row
            groups[(key,str(row.get("source_id")))]=row
            row["duplicate_of"] = None
            continue
        source = row.get("source_id")
        scoped = (key, str(source))
        head = groups.get(scoped, groups[key])
        if not unidentified(source):
            groups.setdefault(scoped, row)
        source_a, source_b = head.get("source_id"), row.get("source_id")
        same_src = not unidentified(source_a) and source_a == source_b
        row["duplicate_of"] = head["row_id"] if same_src else None
        row["duplicate_kind"] = "duplicate_record" if same_src else "same_key_different_source"
        if same_src:
            merged += 1
            head.setdefault("merged_row_ids", []).append(row["row_id"])
            changes.append({"row_id": row["row_id"], "field": ",".join(dedupe_on),
                            "rule_id": "R-012", "before": row["row_id"],
                            "after": "merged into %s" % head["row_id"],
                            "formula": "key = %s" % _short(str(key)),
                            "note": "同源同值重复记录，合并"})
        else:
            issues.append({"row_id": row["row_id"], "field": ",".join(dedupe_on),
                           "code": "same_key_different_source",
                           "detail": "与 %s 清洗后同值但来源不同（%s vs %s）"
                                     % (head["row_id"], head.get("source_id"), row.get("source_id")),
                           "action": "确认是重复实验还是两次独立实验；本次不合并"})

    # R-013 冲突
    conflicts = 0
    if key_fields:
        buckets = {}
        for row in cleaned:
            if row.get("duplicate_of") or any(unidentified(row.get(k)) for k in key_fields):
                continue
            kk = tuple(json.dumps(row.get(k), ensure_ascii=False, sort_keys=True) for k in key_fields)
            for f in fields:
                c = row["_cells"].get(f["name"])
                if (str(row["row_id"]),f["name"]) in unsafe or c is None or c.kind in ("missing", "text"):
                    continue
                buckets.setdefault((kk, f["name"]), []).append((row["row_id"], c.key()))
        for (kk, fname), items in buckets.items():
            distinct = {}
            for rid, key in items:
                distinct.setdefault(key, []).append(rid)
            if len(distinct) > 1:
                conflicts += len(distinct) - 1
                groups_txt = "；".join("%s=%s" % ("/".join(v), k) for k, v in distinct.items())
                issues.append({"row_id": "/".join(it[0] for it in items), "field": fname,
                               "code": "value_conflict",
                               "detail": "同物质键同字段有 %d 个不同值：%s" % (len(distinct), groups_txt),
                               "action": "确认是条件差异还是抽错，选定前不参与统计"})

    # 组装 clean_table（去掉内部对象）
    rows_out = []
    for row in cleaned:
        row.pop("_cells", None)
        rows_out.append(row)

    pending = sorted(issues, key=lambda x: (str(x.get("row_id")), str(x.get("field")), x["code"]))
    by_code = {}
    for it in pending:
        by_code[it["code"]] = by_code.get(it["code"], 0) + 1

    summary = {
        "rows_in": len(doc["rows"]),
        "rows_out": len(rows_out),
        "fields": [f["name"] for f in fields],
        "cells": len(rows_out) * len(fields),
        "changes": len(changes),
        "duplicates_merged": merged,
        "duplicates_flagged": sum(1 for r in rows_out if r.get("duplicate_of")
                                  and r.get("duplicate_kind") == "same_key_different_source"),
        "dedupe_skipped_missing": dedupe_skipped,
        "conflicts": conflicts,
        "pending": len(pending),
        "pending_by_code": by_code,
        "unmapped_fields": unmapped,
        "field_map_renames": changed_cols,
        "rules_disabled": sorted(disabled),
    }
    status = "partial" if pending else "success"
    if pending and all(i["code"] == "missing_value" for i in pending):
        status = "partial"

    os.makedirs(out_dir, exist_ok=True)
    outputs = ["clean_table.json", "changes.jsonl", "pending.json", "report.md", "result.json"]

    write_json(os.path.join(out_dir, "clean_table.json"), {
        "case_id": case_id,
        "columns": ["row_id", "source_id"] + key_fields + [f["name"] for f in fields],
        "units": {f["name"]: f.get("unit") for f in fields},
        "rows": rows_out,
        "unmapped_fields": unmapped,
        "summary": summary,
    })

    with open(os.path.join(out_dir, "changes.jsonl"), "w", encoding="utf-8") as f:
        for c in changes:
            f.write(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n")

    write_json(os.path.join(out_dir, "pending.json"), {
        "case_id": case_id,
        "count": len(pending),
        "by_code": by_code,
        "items": pending,
    })

    res = {
        "case_id": case_id,
        "status": status,
        "outputs": outputs,
        "summary": summary,
        "rules_applied": _rules_applied(changes, disabled),
        "issues": pending,
        "limits": [
            "只处理 case.json 里声明的字段；未映射列只上报不改写",
            "无法解析的单位不换算，值保留但 unit 为 null 并进待确认清单",
            "区间值保留两端，不做中点/单端代表",
            "不判断数值的科学合理性，越界只上报",
        ],
    }
    write_json(os.path.join(out_dir, "result.json"), res)
    _write_report(out_dir, case_id, status, summary, changes, pending, unmapped, doc)

    print(json.dumps({"status": status, "case_id": case_id,
                      "rows": len(rows_out), "changes": len(changes),
                      "pending": len(pending), "out_dir": out_dir}, ensure_ascii=False))
    return 0 if status == "success" else 1


def _short(key: str, n: int = 96) -> str:
    return key if len(key) <= n else key[:n] + "..."


def _rules_applied(changes, disabled):
    seen = {}
    for c in changes:
        seen[c["rule_id"]] = seen.get(c["rule_id"], 0) + 1
    out = []
    for r in RULES:
        if r["id"] in disabled:
            out.append({"id": r["id"], "name": r["name"], "state": "disabled", "hits": 0})
        else:
            out.append({"id": r["id"], "name": r["name"], "state": "enabled",
                        "hits": seen.get(r["id"], 0)})
    return out


def _write_report(out_dir, case_id, status, summary, changes, pending, unmapped, doc):
    lines = []
    lines.append("# 文献数据清洗报告 · %s" % case_id)
    lines.append("")
    lines.append("- 状态：`%s`" % status)
    lines.append("- 输入行 %d，输出行 %d，字段 %s"
                 % (summary["rows_in"], summary["rows_out"], ", ".join(summary["fields"])))
    lines.append("- 变更记录 %d 条，待确认 %d 条" % (summary["changes"], summary["pending"]))
    lines.append("")
    lines.append("## 1. 变更统计（按规则）")
    lines.append("")
    lines.append("| 规则 | 名称 | 命中次数 |")
    lines.append("|---|---|---|")
    cnt = {}
    for c in changes:
        cnt[c["rule_id"]] = cnt.get(c["rule_id"], 0) + 1
    for r in RULES:
        if cnt.get(r["id"]) or r["id"] in (doc.get("disable_rules") or []):
            lines.append("| %s | %s | %d |" % (r["id"], r["name"], cnt.get(r["id"], 0)))
    lines.append("")
    lines.append("## 2. 待人工确认（%d 条）" % len(pending))
    lines.append("")
    if not pending:
        lines.append("没有待确认项。")
    else:
        lines.append("| 行 | 字段 | 代码 | 说明 | 建议动作 |")
        lines.append("|---|---|---|---|---|")
        for it in pending:
            lines.append("| %s | %s | `%s` | %s | %s |"
                         % (it.get("row_id"), it.get("field"), it["code"],
                            _md(it["detail"]), _md(it["action"])))
    lines.append("")
    lines.append("## 3. 未映射字段（%d）" % len(unmapped))
    lines.append("")
    lines.append(", ".join("`%s`" % u for u in unmapped) if unmapped else "无。")
    lines.append("")
    lines.append("## 4. 口径")
    lines.append("")
    lines.append("- 每个被改动的值在 `changes.jsonl` 里都有 `rule_id` + `before` + `after` + `formula`，")
    lines.append("  可按 `row_id` 回到 `case.json` 的输入行。")
    lines.append("- 缺失保持 `null`，未做插值；单位解析不了则 `unit=null` 且进待确认。")
    lines.append("- 区间值两端分别换算并保留区间，未折叠成单值。")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _md(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


def main(argv=None):
    ap = argparse.ArgumentParser(description="文献提取记录清洗与标准化")
    ap.add_argument("case_dir", help="包含 case.json 的目录")
    ap.add_argument("out_dir", help="输出目录（不存在会创建）")
    args = ap.parse_args(argv)
    return run(args.case_dir, args.out_dir)


if __name__ == "__main__":
    sys.exit(main())
