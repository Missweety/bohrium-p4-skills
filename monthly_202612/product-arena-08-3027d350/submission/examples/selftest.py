#!/usr/bin/env python3
"""selftest - 真实调用 kernel.py init/index + doc_structure.py + kernel.py emit/check。

正例用 examples/fixture/ 的**合成**单页 markdown 论文；负例分别制造
"corpus 缺失"与"case.json 非法 JSON"。
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
KERNEL = os.path.join(SCRIPTS, "kernel.py")
DOC = os.path.join(SCRIPTS, "doc_structure.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")

ASSERTIONS = []


def rel(path):
    absolute = os.path.abspath(path)
    return os.path.relpath(absolute, ROOT) if absolute.startswith(ROOT) else absolute


def scrub(text):
    return str(text).replace(ROOT, "<pkg>")


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": scrub(evidence)})
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + scrub(evidence))
    return bool(ok)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT)


def write_evidence(out_dir, procs, sections):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        for label, proc in procs:
            fh.write("$ %s\nexit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                     % (label, proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for label, proc in procs:
            fh.write(json.dumps({"event": "step", "step": label, "code": proc.returncode},
                                ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "stats", "value": (sections or {}).get("stats")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("sections.json", "locator_table.csv", "structure.md", "result.json"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        if os.path.exists(p):
            with open(p, "rb") as fh:
                digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    work_dir = os.path.join(OUT, "positive_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    os.makedirs(out_dir)
    os.makedirs(work_dir)

    case = rel(os.path.join(FIXTURE, "case.json"))
    init = run([sys.executable, KERNEL, "init", "--case", case, "--out", rel(work_dir)])
    check("kernel init 成功", init.returncode == 0, "exit=%d" % init.returncode)
    contract = load(os.path.join(work_dir, "contract.json"), {})
    check("contract.json 记录 case_id 与契约字段",
          contract.get("case_id") == "synthetic-pa08-structure"
          and bool((contract.get("contract") or {}).get("fields")),
          "contract.json:case_id=%r" % contract.get("case_id"))

    index = run([sys.executable, KERNEL, "index", "--case", case,
                 "--materials", rel(os.path.join(FIXTURE, "materials")),
                 "--out", rel(work_dir)])
    check("kernel index 成功且生成 corpus.txt",
          index.returncode == 0 and os.path.exists(os.path.join(work_dir, "corpus.txt")),
          "exit=%d" % index.returncode)

    doc = run([sys.executable, DOC, "--input", rel(os.path.join(work_dir, "corpus.txt")),
               "--out", rel(work_dir)])
    sections = load(os.path.join(work_dir, "sections.json"))
    check("doc_structure 成功", doc.returncode == 0 and sections is not None,
          "exit=%d" % doc.returncode)
    if sections is None:
        return
    stats = sections.get("stats") or {}
    check("统计：1 篇 1 页 16 块 8 节",
          stats.get("documents") == 1 and stats.get("pages") == 1
          and len(sections.get("blocks") or []) == 16
          and len(sections.get("sections") or []) == 8,
          "docs=%r pages=%r blocks=%d sections=%d"
          % (stats.get("documents"), stats.get("pages"),
             len(sections.get("blocks") or []), len(sections.get("sections") or [])))
    check("块类型计数与块列表一致",
          sum((stats.get("block_counts") or {}).values()) == len(sections.get("blocks") or []),
          "block_counts=%s" % stats.get("block_counts"))

    secs = sections.get("sections") or []
    check("章节层级不跳跃（每次最多降一级）",
          all(b.get("level", 1) - a.get("level", 1) <= 1 for a, b in zip(secs, secs[1:])),
          "levels=%s" % [s.get("level") for s in secs])
    check("章节标题与原文行号对得上",
          all(open(os.path.join(FIXTURE, "materials", "paper.md"), encoding="utf-8")
              .read().splitlines()[s["line_start"] - 1].replace("#", "").strip()
              .endswith(s["title"].strip())
              for s in secs),
          "逐节核对 line_start 指向的原文")
    check("章节标题保留原编号（markdown 标题不拆号）",
          any(s.get("title") == "1 Introduction" for s in secs)
          and any(s.get("title") == "2.1 Materials" for s in secs),
          "titles=%s" % [s.get("title") for s in secs])

    blocks = sections.get("blocks") or []
    check("block_id 唯一且连续",
          [b["block_id"] for b in blocks] == ["B%04d" % i for i in range(1, len(blocks) + 1)],
          "block_id 序列首尾=%s..%s" % (blocks[0]["block_id"], blocks[-1]["block_id"]))
    loc_re = re.compile(r"^p(\d+):L(\d+)-L(\d+)$")
    bad_loc = [b["block_id"] for b in blocks
               if not loc_re.match(b.get("lines") or "")
               or int(loc_re.match(b["lines"]).group(2)) > int(loc_re.match(b["lines"]).group(3))]
    check("每个块都有可解析的行号区间", not bad_loc,
          "行号无法解析或起止倒置：%s" % (bad_loc[:3] or "无"))
    check("图表标题被识别为 caption",
          sum(1 for b in blocks if b["type"] == "caption") == 2
          and all(any(k in b["text"] for b in blocks if b["type"] == "caption")
                  for k in ("Figure 1.", "Table 1.")),
          "captions=%s" % [b["text"][:22] for b in blocks if b["type"] == "caption"])
    check("块颜色字段 file 使用相对路径",
          all(not b["file"].startswith("/") for b in blocks),
          "块文件=%s" % sorted({b["file"] for b in blocks}))

    loc_rows = read_csv(os.path.join(work_dir, "locator_table.csv"))
    check("locator_table.csv 覆盖全部块",
          len(loc_rows) == len(blocks) and all(r.get("block_id") for r in loc_rows),
          "locator_table.csv=%d vs blocks=%d" % (len(loc_rows), len(blocks)))
    md = os.path.join(work_dir, "structure.md")
    body = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("structure.md 含层级与定位",
          "结构大纲" in body and "Hydrogen evolution on MoS2 catalysts" in body
          and "(p1-" in body,
          "structure.md 关键字")

    payload = {
        "fields": {
            "case_id": "synthetic-pa08-structure",
            "status": "ok",
            "answer": ("文档 %d 篇 / %d 页 / %d 块 / %d 节；最深 %d 级；图表标题 %d 条。"
                       % (stats.get("documents"), stats.get("pages"), len(blocks), len(secs),
                          max(s.get("level") or 1 for s in secs),
                          sum(1 for b in blocks if b["type"] == "caption"))),
            "structure": {"documents": sections.get("documents"),
                          "stats": stats, "sections": secs},
            "evidence": [{"claim": "章节标题", "source_path": s["file"],
                          "locator": "p%d:L%d" % (s["page_start"], s["line_start"]),
                          "quote": s["title"]} for s in secs[:3]],
            "uncertainty": ["合成夹具为单页 markdown；多页 PDF、双栏与扫描件的阅读顺序未验证"],
            "limits": "只恢复结构（章节/块/定位），不做内容摘要，不做 OCR 或版面视觉核对。",
        }
    }
    draft = os.path.join(out_dir, "draft.json")
    with open(draft, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    emit = run([sys.executable, KERNEL, "emit", "--draft", rel(draft),
                "--contract-dir", rel(work_dir), "--out", rel(out_dir)])
    result = load(os.path.join(out_dir, "result.json"))
    check("kernel emit 产出 result.json",
          emit.returncode == 0 and result is not None, "exit=%d" % emit.returncode)
    if result:
        check("result.json 回填契约字段",
              all(k in result for k in ("case_id", "status", "answer", "structure",
                                        "evidence", "uncertainty", "limits")),
              "result.json keys=%s" % sorted(result))
        check("evidence 指向真实章节行",
              all(e.get("quote") and e.get("locator") for e in result.get("evidence") or []),
              "evidence 条数=%d" % len(result.get("evidence") or []))
    chk = run([sys.executable, KERNEL, "check", "--out", rel(out_dir),
               "--contract-dir", rel(work_dir), "--work-dir", rel(work_dir)])
    check("kernel check 通过", chk.returncode == 0, "exit=%d" % chk.returncode)

    shutil.copyfile(os.path.join(work_dir, "sections.json"),
                    os.path.join(out_dir, "sections.json"))
    shutil.copyfile(os.path.join(work_dir, "locator_table.csv"),
                    os.path.join(out_dir, "locator_table.csv"))
    shutil.copyfile(os.path.join(work_dir, "structure.md"),
                    os.path.join(out_dir, "structure.md"))
    write_evidence(out_dir, [("kernel.py init", init), ("kernel.py index", index),
                             ("doc_structure.py", doc), ("kernel.py emit", emit),
                             ("kernel.py check", chk)], sections)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def negative_missing_corpus():
    out_dir = os.path.join(OUT, "negative_missing_corpus")
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    proc = run([sys.executable, DOC, "--input",
                rel(os.path.join(OUT, "no_such_corpus.txt")), "--out", rel(out_dir)])
    check("负例 corpus_missing 被拒绝", proc.returncode != 0,
          "exit=%d" % proc.returncode)
    check("负例 corpus_missing 拒绝码=corpus_missing",
          "corpus not found" in ((proc.stderr or "") + (proc.stdout or "")).lower(),
          "stdout=%r, stderr=%r"
          % ((proc.stdout or "").strip()[:60], (proc.stderr or "").strip()[:60]))
    check("负例 corpus_missing 不产出 sections.json",
          not os.path.exists(os.path.join(out_dir, "sections.json")),
          "sections.json 存在=%s" % os.path.exists(os.path.join(out_dir, "sections.json")))


def negative_bad_case():
    out_dir = os.path.join(OUT, "negative_bad_case")
    work = os.path.join(OUT, "negative_bad_case_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    bad = os.path.join(OUT, "bad_case.json")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write('{"case_id": "x", ')
    proc = run([sys.executable, KERNEL, "init", "--case", rel(bad), "--out", rel(work)])
    contract = load(os.path.join(work, "contract.json"), {})
    check("负例 case_invalid 被拒绝", proc.returncode != 0,
          "exit=%d" % proc.returncode)
    check("负例 case_invalid 写入 blocked 契约",
          contract.get("status") == "blocked", "contract.status=%r" % contract.get("status"))
    check("负例 case_invalid 不产出可用契约字段",
          not (contract.get("contract") or {}).get("fields"),
          "contract.fields=%r" % (contract.get("contract") or {}).get("fields"))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    negative_missing_corpus()
    negative_bad_case()

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
