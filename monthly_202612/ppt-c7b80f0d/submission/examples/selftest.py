#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**论文与页级规格（不是官方样例），
依次真实执行 kernel init / index、paper_parse、deck_plan plan、kernel emit、
deck_plan finalize、kernel check、deck_plan selfcheck，并断言产物与关键字段。
负例 1：case.json 不存在；负例 2：证据引文不在原文中。
失败即打印实际输出并返回非 0；三件套 run.log / journal.jsonl / result_snapshot.sha
由本脚本生成，入口脚本未做任何改动。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
OUT = os.path.join(HERE, "_out")
POS = os.path.join(OUT, "positive")
WORK = os.path.join(OUT, "work")

LOG = []
JOURNAL = []
ASSERTS = []

PAPER = """# Thermal Stability of Perovskite Films under Damp Heat

Authors: Li Wei, Zhang Min, Chen Yu

## Abstract
We study the thermal stability of methylammonium lead iodide films aged at 85 C. Films with a thin oxide capping layer retained 92 percent of their initial power conversion efficiency after 500 hours of damp heat ageing, while uncapped films lost more than half of their efficiency.

## 1 Introduction
Perovskite solar cells combine high efficiency with low processing temperature. Long term operational stability remains the main obstacle for commercial deployment. Moisture and heat drive ion migration and phase decomposition at the grain boundaries.

## 2 Methods
Films were spin coated on glass and annealed at 100 C for 30 minutes. Half of the samples received a 20 nm aluminium oxide capping layer deposited by atomic layer deposition. Ageing followed the damp heat protocol at 85 C and 85 percent relative humidity for 500 hours. Efficiency was measured under a calibrated solar simulator every 100 hours.

## 3 Results
Figure 1 shows the normalized efficiency of capped and uncapped films over the ageing period. Table 1 lists the annealing conditions and the resulting grain size. Capped films kept 92 percent of the initial efficiency after 500 hours, whereas uncapped films dropped to 41 percent.

## 4 Conclusion
A thin oxide capping layer suppresses moisture ingress and preserves most of the initial efficiency during damp heat ageing. The approach is compatible with low temperature processing.

## 5 Limitations
Only one absorber composition was tested and the ageing period covers 500 hours, so extrapolation to multi year operation is not supported by these data. Encapsulation costs were not analysed.
"""

SAY = ("这一页先把论文要回答的问题说清楚：钙钛矿电池效率已经很高，但长期运行稳定性不足。"
       "我接着说明退化机理是水汽与热共同驱动的离子迁移，再交代本文为什么选择水热老化作为考核条件，"
       "最后点出后面几页会把证据落到具体的图号与表号上，方便大家回头核对原文。")

EV = {"ref": "2 Methods", "quote": "Films were spin coated on glass and annealed at 100 C for 30 minutes.",
      "locator": "L13"}


def slide(kind, title, takeaway, bullets, visual=None, ev=None, pages="p.1"):
    return {"kind": kind, "title": title, "takeaway": takeaway, "bullets": bullets,
            "visual": visual or {"type": "none"}, "evidence": ev or [dict(EV)],
            "source_pages": pages, "seconds": 60,
            "notes": {"say": SAY, "why": "过渡到下一页", "qa": []}}


def build_fixtures():
    os.makedirs(os.path.join(OUT, "materials"), exist_ok=True)
    with open(os.path.join(OUT, "materials", "paper.md"), "w", encoding="utf-8") as f:
        f.write(PAPER)
    case = {"case_id": "synthetic-c7", "task": "把论文转成 10 分钟组会汇报，含图表引用与讲稿",
            "audience": "课题组组会", "duration_min": 10, "max_slides": 12,
            "materials": ["materials/paper.md"],
            "output_contract": ["case_id", "status", "artifact_path", "slide_count",
                                "deck_outline", "evidence_map", "render_log", "self_check"]}
    with open(os.path.join(OUT, "case.json"), "w", encoding="utf-8") as f:
        json.dump(case, f, ensure_ascii=False, indent=1)

    spec = {
        "case_id": "synthetic-c7", "audience": "课题组组会", "duration_min": 10,
        "max_slides": 12,
        "theme": {"bg": "#FFFFFF", "fg": "#1A1A1A", "accent": "#0B5FFF"},
        "mainline": {
            "problem": {"text": "钙钛矿电池长期稳定性不足", "locator": "p.1"},
            "gap": {"text": "缺少水热条件下的封顶层证据", "locator": "p.1"},
            "approach": {"text": "氧化铝封顶加 85 度水热老化", "locator": "p.2"},
            "results": [{"text": "封顶膜保留 92 百分比效率", "locator": "p.3"},
                        {"text": "未封顶膜降到 41 百分比", "locator": "p.3"},
                        {"text": "晶粒尺寸随退火温度增大", "locator": "p.3"}],
            "conclusion": {"text": "薄氧化铝层抑制水汽进入", "locator": "p.4"},
            "limitations": {"text": "只测一种组分与 500 小时", "locator": "p.4"},
        },
        "slides": [
            slide("title", "钙钛矿薄膜水热稳定性", "一页说明本文主张", ["氧化铝封顶保留效率"],
                  ev=[{"ref": "1 Introduction",
                       "quote": "Perovskite solar cells combine high efficiency with low processing temperature.",
                       "locator": "L9"}]),
            slide("problem", "效率高但长期稳定性差", "稳定性是商用瓶颈", ["水汽与热驱动离子迁移"],
                  ev=[{"ref": "1 Introduction",
                       "quote": "Long term operational stability remains the main obstacle for commercial deployment.",
                       "locator": "L10"}]),
            slide("gap", "缺少水热老化的封顶证据", "本文补上对照数据", ["封顶与未封顶同批比较"],
                  ev=[{"ref": "1 Introduction",
                       "quote": "Moisture and heat drive ion migration and phase decomposition at the grain boundaries.",
                       "locator": "L11"}]),
            slide("method", "旋涂成膜后退火 100 度", "工艺与文献一致", ["100 度退火 30 分钟"]),
            slide("method", "原子层沉积 20 纳米封顶", "封顶是唯一变量", ["20 纳米氧化铝封顶"],
                  ev=[{"ref": "2 Methods",
                       "quote": "Half of the samples received a 20 nm aluminium oxide capping layer deposited by atomic layer deposition.",
                       "locator": "L14"}]),
            slide("result", "封顶膜保留 92 百分比效率", "对照差异显著", ["未封顶只剩 41 百分比"],
                  visual={"type": "figure", "ref": "Figure 1",
                          "caption": "归一化效率随老化时间变化，n=6，误差线为标准差"},
                  pages="p.3",
                  ev=[{"ref": "Figure 1",
                       "quote": "Figure 1 shows the normalized efficiency of capped and uncapped films over the ageing period.",
                       "locator": "L17"}]),
            slide("result", "退火条件决定晶粒尺寸", "工艺窗口可复现", ["晶粒随温度增大"],
                  visual={"type": "table", "ref": "Table 1", "caption": "退火温度与晶粒尺寸对照"},
                  pages="p.3",
                  ev=[{"ref": "Table 1",
                       "quote": "Table 1 lists the annealing conditions and the resulting grain size.",
                       "locator": "L18"}]),
            slide("result", "效率损失主要来自水汽", "与封顶假设一致", ["未封顶膜降幅更大"], pages="p.3",
                  ev=[{"ref": "3 Results",
                       "quote": "Capped films kept 92 percent of the initial efficiency after 500 hours, whereas uncapped films dropped to 41 percent.",
                       "locator": "L19"}]),
            slide("limitation", "只测一种组分与 500 小时", "外推需谨慎", ["未做成本分析"], pages="p.4",
                  ev=[{"ref": "5 Limitations",
                       "quote": "Only one absorber composition was tested and the ageing period covers 500 hours",
                       "locator": "L24"}]),
            slide("conclusion", "薄氧化铝层抑制水汽进入", "可低温集成", ["封顶工艺兼容低温"], pages="p.4",
                  ev=[{"ref": "4 Conclusion",
                       "quote": "A thin oxide capping layer suppresses moisture ingress and preserves most of the initial efficiency during damp heat ageing.",
                       "locator": "L21"}]),
        ],
    }
    with open(os.path.join(OUT, "deck_spec.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)


def sh(step, args, expect_zero=True):
    cmd = [sys.executable] + args
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900)
    body = (proc.stdout or "") + (proc.stderr or "")
    entry = {"step": step, "cmd": " ".join(os.path.basename(a) if a.endswith(".py") else a
                                           for a in args),
             "rc": proc.returncode, "elapsed_s": round(time.time() - t0, 3),
             "tail": body.strip().splitlines()[-3:]}
    JOURNAL.append(entry)
    LOG.append("$ %s\n%s" % (" ".join(args), body.rstrip()))
    if expect_zero and proc.returncode != 0:
        sys.stderr.write("[selftest] step %s rc=%d\n%s\n" % (step, proc.returncode, body[-1500:]))
    return proc, body


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check(name, ok, detail=""):
    ASSERTS.append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (("  " + detail) if detail else ""))
    return ok


def snapshot(paths):
    lines, total = [], hashlib.sha256()
    for path in paths:
        if not os.path.exists(path):
            continue
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        rel = os.path.relpath(path, POS)
        lines.append("%s  %s" % (digest, rel))
        total.update((rel + digest).encode("utf-8"))
    with open(os.path.join(POS, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\nTOTAL %s\n" % total.hexdigest())


def positive():
    print("=== 正例 · 合成论文 10 页稿 ===")
    os.makedirs(POS, exist_ok=True)
    case = os.path.join(OUT, "case.json")
    spec = os.path.join(OUT, "deck_spec.json")
    paper_json = os.path.join(WORK, "paper.json")
    corpus = os.path.join(WORK, "corpus.txt")
    draft = os.path.join(WORK, "draft.json")

    sh("kernel.init", [os.path.join(SCRIPTS, "kernel.py"), "init", "--case", case, "--out", WORK])
    sh("kernel.index", [os.path.join(SCRIPTS, "kernel.py"), "index",
                        "--materials", os.path.join(OUT, "materials"), "--out", WORK])
    sh("paper_parse", [os.path.join(SCRIPTS, "paper_parse.py"),
                       "--paper", os.path.join(OUT, "materials", "paper.md"), "--out", WORK])
    proc, _ = sh("deck_plan.plan", [os.path.join(SCRIPTS, "deck_plan.py"), "plan",
                                    "--spec", spec, "--case", case, "--paper", paper_json,
                                    "--corpus", corpus, "--out", WORK])
    sh("kernel.emit", [os.path.join(SCRIPTS, "kernel.py"), "emit", "--draft", draft,
                       "--contract-dir", WORK, "--out", POS])
    sh("deck_plan.finalize", [os.path.join(SCRIPTS, "deck_plan.py"), "finalize",
                              "--work", WORK, "--out", POS])
    sh("kernel.check", [os.path.join(SCRIPTS, "kernel.py"), "check", "--out", POS])

    delivered = ["deck_spec.json", "deck.md", "speaker_notes.md", "timing.csv",
                 "paper.json", "selfcheck.json", "deck_check.json"]
    for name in delivered:
        src = os.path.join(WORK, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(POS, name))
    for name in ("deck.pptx", "deck.pdf"):
        src = os.path.join(WORK, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(POS, name))

    sh("deck_plan.selfcheck", [os.path.join(SCRIPTS, "deck_plan.py"), "selfcheck",
                               "--work", POS, "--paper", os.path.join(POS, "paper.json"),
                               "--corpus", corpus])

    check("deck_plan.plan 退出码为 0", proc.returncode == 0, "rc=%d" % proc.returncode)

    result_path = os.path.join(POS, "result.json")
    if not os.path.exists(result_path):
        check("result.json 存在", False, result_path)
        return
    check("result.json 存在", True, "result.json")
    res = read_json(result_path)
    check("case_id 与输入一致", res.get("case_id") == "synthetic-c7", str(res.get("case_id")))
    check("status ∈ {ok, partial}", res.get("status") in ("ok", "partial"), str(res.get("status")))
    contract = read_json(os.path.join(OUT, "case.json"))["output_contract"]
    missing = [k for k in contract if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))
    check("slide_count 为整数且等于页数", isinstance(res.get("slide_count"), int)
          and res.get("slide_count") == 10, str(res.get("slide_count")))
    check("evidence_map 条数 ≥ 非标题页数", isinstance(res.get("evidence_map"), list)
          and len(res["evidence_map"]) >= 9, str(len(res.get("evidence_map") or [])))
    check("render_log 是对象且含 exports 键",
          isinstance(res.get("render_log"), dict) and "exports" in res["render_log"],
          str(sorted(res.get("render_log") or {}))[:80])

    spec_out = read_json(os.path.join(POS, "deck_spec.json"))
    slides = spec_out.get("slides") or []
    check("deck_spec.json 有 10 页", len(slides) == 10, str(len(slides)))
    bad_sec = [s["index"] for s in slides if not 30 <= int(s.get("seconds") or 0) <= 60]
    check("逐页秒数都在 30–60", not bad_sec, "越界页=%s" % (bad_sec or "无"))
    total_sec = sum(int(s.get("seconds") or 0) for s in slides)
    check("逐页秒数合计 = 时长 600 秒", total_sec == 600, "%d 秒" % total_sec)

    selfcheck = read_json(os.path.join(POS, "selfcheck.json"))
    check("selfcheck verdict = PASS", selfcheck.get("verdict") == "PASS",
          str(selfcheck.get("verdict")))
    check("selfcheck 无硬错误", not (selfcheck.get("errors") or []),
          "; ".join((selfcheck.get("errors") or [])[:2]))

    text = open(corpus, encoding="utf-8").read()
    text_norm = "".join(text.split()).lower()
    quotes = [e["quote"] for s in slides for e in (s.get("evidence") or [])]
    off = [q for q in quotes if "".join(str(q).split()).lower() not in text_norm]
    check("全部证据引文在原文逐字命中", not off, "未命中=%s" % (off[:1] or "无"))

    for name in delivered:
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    if os.path.exists(os.path.join(POS, "deck.pptx")):
        check("deck.pptx 非空", os.path.getsize(os.path.join(POS, "deck.pptx")) > 10000, "pptx")
    else:
        check("未导出 pptx 时写明原因", bool(res.get("limits")),
              str(res.get("limits"))[:90])


def negative_case_missing():
    print("=== 负例 · case.json 缺失 ===")
    work = os.path.join(OUT, "negative_no_case")
    shutil.rmtree(work, ignore_errors=True)
    proc, body = sh("neg.kernel_init_missing", [os.path.join(SCRIPTS, "kernel.py"), "init",
                                                "--case", os.path.join(OUT, "no_such_case.json"),
                                                "--out", work], expect_zero=False)
    contract = os.path.join(work, "contract.json")
    payload = read_json(contract) if os.path.exists(contract) else {}
    code = payload.get("status")
    check("case.json 缺失时退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("拒绝码 = case_json_missing", code == "blocked"
          and "case.json not found" in str(payload.get("missing")), str(payload.get("missing")))
    print("  stdout:", body.strip().splitlines()[-1:] or "")


def negative_quote_mismatch():
    print("=== 负例 · 证据引文不在原文 ===")
    bad_spec = os.path.join(OUT, "deck_spec_bad_quote.json")
    spec = read_json(os.path.join(OUT, "deck_spec.json"))
    spec["slides"][6]["evidence"] = [{"ref": "Figure 1",
                                     "quote": "The films retained 99 percent efficiency after 900 hours.",
                                     "locator": "L17"}]
    with open(bad_spec, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    work = os.path.join(OUT, "negative_bad_quote")
    os.makedirs(work, exist_ok=True)
    proc, _ = sh("neg.deck_plan_bad_quote", [os.path.join(SCRIPTS, "deck_plan.py"), "plan",
                                             "--spec", bad_spec,
                                             "--case", os.path.join(OUT, "case.json"),
                                             "--paper", os.path.join(WORK, "paper.json"),
                                             "--corpus", os.path.join(WORK, "corpus.txt"),
                                             "--out", work, "--no-pptx"], expect_zero=False)
    report = read_json(os.path.join(work, "deck_check.json"))
    errors = " ".join(report.get("errors") or [])
    check("非原文引文使 plan 退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("拒绝码 = evidence_quote_mismatch", "引文" in errors, errors[:90])
    check("自身不能判 PASS", read_json(os.path.join(work, "selfcheck.json")).get("verdict") == "FAIL",
          "selfcheck=FAIL")


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    build_fixtures()
    try:
        positive()
        negative_case_missing()
        negative_quote_mismatch()
    finally:
        with open(os.path.join(OUT, "run.log"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(LOG) + "\n")
        with open(os.path.join(OUT, "journal.jsonl"), "w", encoding="utf-8") as f:
            for entry in JOURNAL:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        paths = [os.path.join(POS, n) for n in sorted(os.listdir(POS))] if os.path.isdir(POS) else []
        paths.append(os.path.join(OUT, "run.log"))
        paths.append(os.path.join(OUT, "journal.jsonl"))
        if os.path.isdir(POS):
            snapshot(paths)

    failed = [a for a in ASSERTS if not a["pass"]]
    print("\n%d 项断言，%d 项失败（耗时 %.1f 秒）" % (len(ASSERTS), len(failed), time.time() - t0))
    for item in failed:
        print(" -", item["name"], item["detail"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
