#!/usr/bin/env python3
"""audit_output.py — 零污染交付闸（标准库）。

检查某一轮交付文本是否：
1) 夹带开场/结尾包装、Markdown 代码围栏或未被要求的 JSON 外壳；
2) 在 quote_verbatim 时与源文逐字一致（允许空白归一化）；
3) 在 faithful_translate/quote_verbatim 时数字与源文一致（澄清提问豁免）；
4) 在 scope=first_sentence 时只改首句、其余源文保持不变。

用法:
  python3 scripts/audit_output.py --request "..." --output out.txt [--source src.txt]
         [--action faithful_translate|quote_verbatim|clean_for_submission|clarify|...]
         [--scope full|first_sentence|...] [--json report.json]
退出码: 0 通过, 1 发现违规, 2 用法/读取错误。
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal,InvalidOperation
import json
import os
import re
import sys

PREFIX_WRAPPER = re.compile(
    r"^\s*(?:好的[，,。!！]?|好[，,]|以下是(?:原文|翻译|译文|摘录|内容|修改后|结果)?[^，。\n]{0,12}[：:]?|"
    r"下面是[^，。\n]{0,12}[：:]?|如下是[^，。\n]{0,12}[：:]?|以下为[^，。\n]{0,12}[：:]?|"
    r"为您(?:翻译|整理|摘录|处理)[^，。\n]{0,12}[：:]?|翻译如下|译文如下|摘录如下|"
    r"Here\s+is\b[^\n]{0,40}[:：]|Here's\b[^\n]{0,40}[:：]|Sure[,!]|Certainly[,!]|"
    r"Below\s+is\b[^\n]{0,40}[:：]|The\s+translation\s+is\b)", re.I)
SUFFIX_WRAPPER = re.compile(
    r"(?:如需|如果需要|如有需要|若有需要|希望(?:这|以上|本次)|如果(?:你|您)(?:还)?需要|"
    r"请(?:告诉我|告知|随时)|欢迎(?:继续)?提问|Let\s+me\s+know|Hope\s+this\s+helps|"
    r"If\s+you\s+need)[^\n]{0,80}[。.!！]?\s*$", re.I)
CODE_FENCE = re.compile(r"^\s*```[^\n]*\n.*```\s*$", re.S)
SENTENCE_END = re.compile(r"[。！？!?\.](?=\s|$|[A-Z一-鿿])")
NUM_RE = re.compile(r"(?<![0-9.])(?:[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?)(?:[ \t]*[%‰])?")


def norm_ws(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _numbers(text):
    text=(text or "").replace("−","-").replace("％","%")
    text=re.sub(r"([0-9])\s*[×x]\s*10\s*(?:\^([+-]?\d+)|([⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+))",
                lambda m:m[1]+"e"+(m[2] or m[3]).translate(str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹","+-0123456789")),text)
    values=Counter()
    for m in NUM_RE.finditer(text):
        t=m[0].replace(",","").strip()
        suffix=t[-1] if t[-1] in "%‰" else ""
        try:
            n=Decimal(t.rstrip("%‰").strip())
        except InvalidOperation:
            n=t
        values[(n,suffix)]+=1
    return values


def first_sentence(text):
    text = (text or "").strip()
    m = next((x for x in SENTENCE_END.finditer(text)
              if not re.search(r"(?:\b(?:Dr|Mr|Mrs|Fig|Eq|Prof|vs)|e\.g|i\.e|et al)\.$",text[:x.end()],re.I)),None)
    if not m:
        return text, ""
    return text[:m.end()], text[m.end():]


def audit_output(request, output, source="", action="", scope="full"):
    violations = []
    out = output or ""
    stripped = out.strip()
    if PREFIX_WRAPPER.search(out):
        violations.append({"code": "wrapper_prefix",
                           "detail": PREFIX_WRAPPER.search(out).group(0)[:60]})
    if SUFFIX_WRAPPER.search(out):
        violations.append({"code": "wrapper_suffix",
                           "detail": SUFFIX_WRAPPER.search(out).group(0)[:60]})
    if CODE_FENCE.match(stripped) and "```" not in (request or ""):
        violations.append({"code": "code_fence", "detail": "输出被 Markdown 代码围栏包裹"})
    if stripped.startswith("{") and stripped.endswith("}") and "json" not in (request or "").lower():
        try:
            json.loads(stripped)
            violations.append({"code": "json_wrapper",
                               "detail": "未被要求却输出 JSON 外壳"})
        except ValueError:
            pass

    if not stripped:
        violations.append({"code":"empty_output","detail":"交付内容为空"})
    checks = {"purity": not violations, "verbatim": None, "numbers": None, "scope": None}

    if source and action in ("quote_verbatim", "faithful_translate", "clean_for_submission"):
        src = norm_ws(source)
        body = norm_ws(PREFIX_WRAPPER.sub("", out))
        # strip known wrapper lines before content comparison
        if action == "quote_verbatim":
            body2 = SUFFIX_WRAPPER.sub("", body).strip()
            ok = body2 == src
            checks["verbatim"] = ok
            if not ok:
                violations.append({"code": "verbatim_mismatch",
                                   "detail": "照录文本与源文不一致（%d vs %d 字符）" % (len(body2), len(src))})
        nums_out,nums_src=_numbers(out),_numbers(source)
        extra=nums_out-nums_src
        missing=nums_src-nums_out if action=="faithful_translate" else Counter()
        checks["numbers"]=not (extra or missing)
        for code,values in (("number_not_in_source",extra),("number_missing",missing)):
            if values:
                violations.append({"code":code,"detail":", ".join(f"{n}{u} × {count}" for (n,u),count in list(values.items())[:10])})
        if scope in ("first_sentence","first_paragraph"):
            def split_tail(text):
                if scope=="first_sentence":
                    return first_sentence(norm_ws(text))
                parts=re.split(r"\r?\n[ \t]*\r?\n",text.strip(),maxsplit=1)
                return parts[0],parts[1] if len(parts)>1 else ""
            _,rest=split_tail(source)
            prefix,after=split_tail(out)
            checks["scope"]=bool(prefix.strip()) and norm_ws(rest)==norm_ws(after)
            if not checks["scope"]:
                violations.append({"code":"scope_leak","detail":"授权范围之外的文本发生增删或替换"})
    return {"ok": not violations, "violations": violations, "checks": checks,
            "action": action, "scope": scope}


def main(argv=None):
    ap = argparse.ArgumentParser(description="零污染交付闸")
    ap.add_argument("--request", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--source", default="")
    ap.add_argument("--action", default="")
    ap.add_argument("--scope", default="full")
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    try:
        with open(a.output, encoding="utf-8") as fh:
            out = fh.read()
        src = ""
        if a.source:
            with open(a.source, encoding="utf-8") as fh:
                src = fh.read()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    report = audit_output(a.request, out, src, a.action, a.scope)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
    else:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
