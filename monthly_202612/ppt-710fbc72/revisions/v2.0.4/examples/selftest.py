#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**模板（python-pptx 建 16:9 母版 +
示例页）、论文与页级规格（不是官方样例），依次真实执行 kernel init / index、
template_fit probe / fit、kernel emit、template_fit finalize、kernel check、
template_fit selfcheck，并断言 result.json 的契约字段、槽位映射、合规报告与导出件。
负例 1：规格里一页都没有；负例 2：模板正文字号 14pt 低于下限。
两者都要求 fit 退出码非 0、compliance.ok=false，且 detail 写明具体原因。
三件套 run.log / journal.jsonl / result_snapshot.sha 由本脚本生成，入口未改动。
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
INP = os.path.join(OUT, "input")
MAT = os.path.join(INP, "materials")
WORK = os.path.join(OUT, "work")
POS = os.path.join(OUT, "positive")

LOG = []
JOURNAL = []
ASSERTS = []

CASE_ID = "synthetic-710"
DELIVERED = ("deck_spec.json", "deck.md", "speaker_notes.md",
             "slot_map.json", "compliance.json", "deck.pptx", "deck.pdf")
CONTRACT = ["template", "artifact_path", "slide_count", "deck_outline", "slot_map",
            "evidence_map", "compliance", "render_log", "self_check", "status"]

PAPER = """# Thermal Stability of Perovskite Films under Damp Heat

## Abstract
We study the thermal stability of methylammonium lead iodide films aged at 85 C. Films with a thin oxide capping layer retained 92 percent of their initial power conversion efficiency after 500 hours of damp heat ageing, while uncapped films lost more than half of their efficiency.

## 1 Introduction
Perovskite solar cells combine high efficiency with low processing temperature. Long term operational stability remains the main obstacle for commercial deployment. Moisture and heat drive ion migration and phase decomposition at the grain boundaries.

## 2 Methods
Films were spin coated on glass and annealed at 100 C for 30 minutes. Half of the samples received a 20 nm aluminium oxide capping layer deposited by atomic layer deposition. Ageing followed the damp heat protocol at 85 C and 85 percent relative humidity for 500 hours.

## 3 Results
Capped films kept 92 percent of the initial efficiency after 500 hours, whereas uncapped films dropped to 41 percent. The capping layer also reduced the density of pinholes at the surface.

## 4 Conclusion
A thin oxide capping layer suppresses moisture ingress and preserves most of the initial efficiency during damp heat ageing. The approach is compatible with low temperature processing.

## 5 Limitations
Only one absorber composition was tested and the ageing period covers 500 hours, so extrapolation to multi year operation is not supported by these data.
"""

SAY = ("这一页先说明钙钛矿电池效率已经很高但长期稳定性不足，接着交代退化机理是水汽与热共同驱动的离子迁移，"
       "最后点出后面会把证据落到具体的段落与数值上，方便大家回到原文核对。")
EV = {"ref": "2 Methods", "quote": "Films were spin coated on glass and annealed at 100 C for 30 minutes.",
      "locator": "L13"}


def slide(kind, title, take, bullets, ev=None):
    return {"kind": kind, "title": title, "takeaway": take, "bullets": bullets,
            "visual": {"type": "none"}, "evidence": [dict(ev or EV)], "seconds": 75,
            "notes": {"say": SAY, "why": "过渡到下一页", "qa": []}}


def build_spec():
    return {
        "case_id": CASE_ID, "audience": "课题组组会", "duration_min": 10, "max_slides": 8,
        "theme": {"bg": "#FFFFFF", "fg": "#1A1A1A", "accent": "#0B5FFF"},
        "mainline": {
            "problem": {"text": "钙钛矿电池长期稳定性不足", "locator": "p.1"},
            "gap": {"text": "缺少水热条件下的封顶层证据", "locator": "p.1"},
            "approach": {"text": "氧化铝封顶加 85 度水热老化", "locator": "p.2"},
            "results": [{"text": "封顶膜保留 92 百分比效率", "locator": "p.2"}],
            "conclusion": {"text": "薄氧化铝层抑制水汽进入", "locator": "p.3"},
            "limitations": {"text": "只测一种组分与 500 小时", "locator": "p.3"},
        },
        "slides": [
            slide("title", "钙钛矿薄膜水热稳定性", "一页说明本文主张", ["氧化铝封顶保留效率"],
                  {"ref": "1 Introduction",
                   "quote": "Perovskite solar cells combine high efficiency with low processing temperature.",
                   "locator": "L7"}),
            slide("problem", "效率高但长期稳定性差", "稳定性是商用瓶颈", ["水汽与热驱动离子迁移"],
                  {"ref": "1 Introduction",
                   "quote": "Long term operational stability remains the main obstacle for commercial deployment.",
                   "locator": "L8"}),
            slide("gap", "缺少水热老化的封顶证据", "本文补上对照数据", ["封顶与未封顶同批比较"],
                  {"ref": "1 Introduction",
                   "quote": "Moisture and heat drive ion migration and phase decomposition at the grain boundaries.",
                   "locator": "L9"}),
            slide("method", "旋涂成膜后退火 100 度", "工艺与文献一致", ["100 度退火 30 分钟"]),
            slide("result", "封顶膜保留 92 百分比效率", "对照差异显著", ["未封顶只剩 41 百分比"],
                  {"ref": "3 Results",
                   "quote": "Capped films kept 92 percent of the initial efficiency after 500 hours, whereas uncapped films dropped to 41 percent.",
                   "locator": "L17"}),
            slide("limitation", "只测一种组分与 500 小时", "外推需谨慎", ["未做成本分析"],
                  {"ref": "5 Limitations",
                   "quote": "Only one absorber composition was tested and the ageing period covers 500 hours",
                   "locator": "L21"}),
            slide("conclusion", "薄氧化铝层抑制水汽进入", "可低温集成", ["封顶工艺兼容低温"],
                  {"ref": "4 Conclusion",
                   "quote": "A thin oxide capping layer suppresses moisture ingress and preserves most of the initial efficiency during damp heat ageing.",
                   "locator": "L19"}),
        ],
    }


def build_template(path, body_pt=None):
    """合成 16:9 模板：默认版式 + 一个示例页（模拟组织方模板里的占位示例）。"""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    if body_pt:
        for ph in prs.slide_layouts[1].placeholders:
            for p in ph.text_frame.paragraphs:
                p.font.size = Pt(body_pt)
    sample = prs.slides.add_slide(prs.slide_layouts[1])
    sample.shapes.title.text = "Template sample page"
    sample.placeholders[1].text = "Replace this sample content."
    prs.save(path)


def dump(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(MAT, exist_ok=True)
    with open(os.path.join(INP, "paper.md"), "w", encoding="utf-8") as f:
        f.write(PAPER)
    build_template(os.path.join(MAT, "template.pptx"))
    build_template(os.path.join(OUT, "tiny_font_template.pptx"), body_pt=14)
    dump(os.path.join(INP, "case.json"), {
        "case_id": CASE_ID, "task": "按给定模板生成 10 分钟组会汇报", "audience": "课题组组会",
        "duration_min": 10, "max_slides": 8, "template": "materials/template.pptx",
        "materials": ["paper.md"], "output_contract": {"required": CONTRACT}})


def rel(path):
    """一律用相对 ROOT 的路径调用，日志与 result.json 里就不会出现本机绝对路径。"""
    return os.path.relpath(path, ROOT)


def sh(step, args, expect_zero=True):
    args = [rel(a) if a.startswith(ROOT) else a for a in args]
    cmd = [sys.executable] + args
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900)
    body = (proc.stdout or "") + (proc.stderr or "")
    JOURNAL.append({"step": step,
                    "cmd": " ".join(os.path.basename(a) if a.endswith(".py") else a for a in args),
                    "rc": proc.returncode, "elapsed_s": round(time.time() - t0, 3),
                    "tail": body.strip().splitlines()[-3:]})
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
        if not os.path.isfile(path):
            continue
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        r = os.path.relpath(path, POS)
        lines.append("%s  %s" % (digest, r))
        total.update((r + digest).encode("utf-8"))
    with open(os.path.join(POS, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\nTOTAL  %s\n" % total.hexdigest())


def positive():
    print("=== 正例 · 合成模板 + 合成论文 + 7 页规格 ===")
    shutil.rmtree(POS, ignore_errors=True)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(POS, exist_ok=True)
    case = os.path.join(INP, "case.json")
    tpl = os.path.join(MAT, "template.pptx")
    dump(os.path.join(OUT, "deck_spec.json"), build_spec())

    steps = [
        ("kernel.init", [os.path.join(SCRIPTS, "kernel.py"), "init", "--case", case, "--out", WORK]),
        ("kernel.index", [os.path.join(SCRIPTS, "kernel.py"), "index", "--materials", INP, "--out", WORK]),
        ("template_fit.probe", [os.path.join(SCRIPTS, "template_fit.py"), "probe",
                                "--template", tpl, "--out", WORK]),
        ("template_fit.fit", [os.path.join(SCRIPTS, "template_fit.py"), "fit",
                              "--spec", os.path.join(OUT, "deck_spec.json"),
                              "--case", case,
                              "--profile", os.path.join(WORK, "template_profile.json"),
                              "--out", WORK, "--template", tpl, "--materials", MAT]),
        ("kernel.emit", [os.path.join(SCRIPTS, "kernel.py"), "emit",
                         "--draft", os.path.join(WORK, "draft.json"),
                         "--contract-dir", WORK, "--out", POS]),
        ("template_fit.finalize", [os.path.join(SCRIPTS, "template_fit.py"), "finalize",
                                   "--work", WORK, "--out", POS]),
    ]
    rcs = []
    for name, args in steps:
        proc, _ = sh(name, args)
        rcs.append((name, proc.returncode))
    bad = [n for n, rc in rcs if rc != 0]
    check("六步流水线全部退出码 0", not bad, "非零步骤=%s" % (bad or "无"))

    for name in DELIVERED:
        src = os.path.join(WORK, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(POS, name))
    sh("kernel.check", [os.path.join(SCRIPTS, "kernel.py"), "check", "--out", POS])
    proc, _ = sh("template_fit.selfcheck", [os.path.join(SCRIPTS, "template_fit.py"),
                                            "selfcheck", "--work", POS])
    check("finalize 后 selfcheck 退出码 0", proc.returncode == 0, "rc=%d" % proc.returncode)

    path = os.path.join(POS, "result.json")
    if not os.path.exists(path):
        check("result.json 存在", False, rel(path))
        return
    check("result.json 存在", True, "result.json")
    res = read_json(path)
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = ok", res.get("status") == "ok", str(res.get("status")))
    check("limits 为空", not str(res.get("limits") or "").strip(), str(res.get("limits"))[:80])

    missing = [k for k in CONTRACT if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))
    check("slide_count = 7 且等于 deck_outline 条数",
          res.get("slide_count") == 7 and len(res.get("deck_outline") or []) == 7,
          "%r / %d" % (res.get("slide_count"), len(res.get("deck_outline") or [])))

    sm = res.get("slot_map") or []
    check("slot_map 条数 = 页数", len(sm) == 7, str(len(sm)))
    check("每页都有来自模板画像的 layout",
          bool(sm) and all(bool(x.get("layout")) for x in sm),
          str([x.get("layout") for x in sm][:3]))

    ev = res.get("evidence_map") or []
    non_title = [s for s in (res.get("deck_outline") or []) if s.get("kind") != "title"]
    check("evidence_map 覆盖所有非标题页", len(ev) >= len(non_title),
          "%d 条 / 非标题页 %d" % (len(ev), len(non_title)))

    comp = res.get("compliance") or {}
    check("compliance.ok 且 errors=0", comp.get("ok") is True and comp.get("errors") == 0,
          "ok=%r errors=%r" % (comp.get("ok"), comp.get("errors")))
    checks = [c.get("check") for c in (comp.get("checks") or [])]
    check("字号与对比度都有检查记录",
          "font_floor" in checks and "contrast" in checks, str(checks[:4]))

    render = res.get("render_log") or {}
    exports = [e.get("path") for e in (render.get("exports") or [])]
    gone = [p for p in exports if not os.path.exists(os.path.join(POS, p))]
    check("render_log.exports 两个导出件都落地",
          {"deck.pptx", "deck.pdf"} <= set(exports) and not gone,
          "exports=%s；缺失=%s" % (exports, gone or "无"))
    check("render_log.pages 条数 = 页数", len(render.get("pages") or []) == 7,
          str(len(render.get("pages") or [])))
    check("render_log.template 只留文件名",
          render.get("template") == "template.pptx", str(render.get("template")))

    sc = res.get("self_check") or {}
    check("self_check.ok 且 errors=0", sc.get("ok") is True and sc.get("errors") == 0,
          "ok=%r errors=%r" % (sc.get("ok"), sc.get("errors")))

    for name in ("deck.pptx", "deck.pdf", "deck.md", "speaker_notes.md"):
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    pptx_path = os.path.join(POS, "deck.pptx")
    if os.path.exists(pptx_path):
        check("deck.pptx 非空", os.path.getsize(pptx_path) > 10000,
              "%d B" % os.path.getsize(pptx_path))


def negative_empty_spec():
    print("=== 负例 · 规格一页都没有 ===")
    d = os.path.join(OUT, "negative_empty_spec")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    spec = build_spec()
    spec["slides"] = []
    dump(os.path.join(d, "deck_spec.json"), spec)
    proc, _ = sh("neg.empty_spec", [os.path.join(SCRIPTS, "template_fit.py"), "fit",
                                    "--spec", os.path.join(d, "deck_spec.json"),
                                    "--case", os.path.join(INP, "case.json"),
                                    "--profile", os.path.join(WORK, "template_profile.json"),
                                    "--out", d,
                                    "--template", os.path.join(MAT, "template.pptx"),
                                    "--no-pptx"], expect_zero=False)
    path = os.path.join(d, "compliance.json")
    comp = read_json(path) if os.path.exists(path) else {}
    detail = " ".join(c.get("detail") or "" for c in (comp.get("checks") or []))
    check("空规格时 fit 退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("compliance.ok=false 且 errors≥1",
          comp.get("ok") is False and (comp.get("errors") or 0) >= 1,
          "ok=%r errors=%r" % (comp.get("ok"), comp.get("errors")))
    check("拒绝理由写明空稿不能判合规", "空稿" in detail, detail[:90])


def negative_tiny_font():
    print("=== 负例 · 模板正文字号 14pt 低于下限 ===")
    d = os.path.join(OUT, "negative_tiny_font")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    tpl = os.path.join(OUT, "tiny_font_template.pptx")
    sh("neg.probe_tiny", [os.path.join(SCRIPTS, "template_fit.py"), "probe",
                          "--template", tpl, "--out", d])
    proc, _ = sh("neg.tiny_font", [os.path.join(SCRIPTS, "template_fit.py"), "fit",
                                   "--spec", os.path.join(OUT, "deck_spec.json"),
                                   "--case", os.path.join(INP, "case.json"),
                                   "--profile", os.path.join(d, "template_profile.json"),
                                   "--out", d, "--template", tpl, "--no-pptx"], expect_zero=False)
    path = os.path.join(d, "compliance.json")
    comp = read_json(path) if os.path.exists(path) else {}
    detail = " ".join(c.get("detail") or "" for c in (comp.get("checks") or []))
    check("14pt 模板时 fit 退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("compliance.ok=false", comp.get("ok") is False, "ok=%r" % (comp.get("ok"),))
    check("拒绝理由指出 body 字号 14 < 18", "14" in detail and "18" in detail, detail[:120])
    check("字号是硬错误级别",
          any(c.get("check") == "font_floor" and c.get("level") == "error"
              for c in (comp.get("checks") or [])),
          str([(c.get("check"), c.get("level")) for c in (comp.get("checks") or [])][:4]))


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    build_fixtures()
    try:
        positive()
        negative_empty_spec()
        negative_tiny_font()
    finally:
        with open(os.path.join(OUT, "run.log"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(LOG) + "\n")
        with open(os.path.join(OUT, "journal.jsonl"), "w", encoding="utf-8") as f:
            for entry in JOURNAL:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        paths = [os.path.join(POS, n) for n in sorted(os.listdir(POS))] if os.path.isdir(POS) else []
        paths += [os.path.join(OUT, "run.log"), os.path.join(OUT, "journal.jsonl")]
        if os.path.isdir(POS):
            snapshot(paths)

    failed = [a for a in ASSERTS if not a["pass"]]
    print("\n%d 项断言，%d 项失败（耗时 %.1f 秒）" % (len(ASSERTS), len(failed), time.time() - t0))
    for item in failed:
        print(" -", item["name"], item["detail"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
