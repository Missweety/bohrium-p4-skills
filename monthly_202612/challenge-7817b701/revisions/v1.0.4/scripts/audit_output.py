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
NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")


def norm_ws(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _numbers(text):
    return {m.group(0).rstrip("%") for m in NUM_RE.finditer(text or "")}


def first_sentence(text):
    text = (text or "").strip()
    m = SENTENCE_END.search(text)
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

    is_clarify = action == "clarify" or (("能不能" in (out or "")) or out.rstrip().endswith(("?", "？"))) \
        and not source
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
        # numbers
        if not (action == "clarify" or out.rstrip().endswith(("?", "？"))):
            nums_out = _numbers(out)
            nums_src = _numbers(source)
            extra = sorted(n for n in nums_out if n not in nums_src)
            checks["numbers"] = not extra
            if extra:
                violations.append({"code": "number_not_in_source",
                                   "detail": "输出出现源文没有的数字：%s" % ", ".join(extra[:10])})
        # scope: first_sentence
        if scope == "first_sentence":
            first, rest = first_sentence(norm_ws(source))
            if rest:
                rest_clean = norm_ws(rest)
                ok = rest_clean and rest_clean in norm_ws(out)
                checks["scope"] = bool(ok)
                if not ok:
                    violations.append({"code": "scope_leak",
                                       "detail": "要求只改首句，但首句之后的源文未保持不变"})
            else:
                checks["scope"] = True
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
