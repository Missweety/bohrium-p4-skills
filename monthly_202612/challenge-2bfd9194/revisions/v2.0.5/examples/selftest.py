#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，全部真实调用 scripts/run_case.py，不做 mock。

  python3 examples/selftest.py

夹具为**合成**材料（最小契约字段构造），不来自官方案例：
  materials/P7/raw/{2024_core.txt, copy_core.txt, report.md, report_v2.md, metadata.csv}
    - copy_core.txt 与 2024_core.txt 字节相同 -> 触发 exact_duplicate
    - report.md / report_v2.md 同名变体     -> 触发 name_variant 版本链
  case.json 给出 case_id / task / materials / directory_template / output_contract

负例：
  N1 case 路径不存在      -> status=blocked，不产出 library
  N2 materials 路径不存在 -> status=blocked，不产出 library

正例输出目录（examples/_out/positive）由本脚本额外写 run.log / journal.jsonl /
result_snapshot.sha 三件套，入口脚本本身不写这三个文件。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
OUT = os.path.join(HERE, "_out")

CONTRACT = {"library": "list", "metadata": "list", "version_relations": "object",
            "operation_evidence": "object", "failures": "list", "status": "string"}

ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_positive_fixture(tmp):
    """用契约字段构造最小合成材料库。"""
    base = os.path.join(tmp, "case")
    mats = os.path.join(base, "materials")
    os.makedirs(os.path.join(mats, "P7", "raw"), exist_ok=True)
    core = ("# Deep-sea sediment core analysis\n\n"
            "DOI: 10.1000/xyz123\nYear: 2024\n")
    with open(os.path.join(mats, "P7", "raw", "2024_core.txt"), "w", encoding="utf-8") as fh:
        fh.write(core)
    with open(os.path.join(mats, "P7", "raw", "copy_core.txt"), "w", encoding="utf-8") as fh:
        fh.write(core)  # 字节相同的重复下载
    with open(os.path.join(mats, "P7", "raw", "report.md"), "w", encoding="utf-8") as fh:
        fh.write("# Working report\n\nfirst draft body\n")
    with open(os.path.join(mats, "P7", "raw", "report_v2.md"), "w", encoding="utf-8") as fh:
        fh.write("# Working report\n\nsecond draft body\n")
    with open(os.path.join(mats, "metadata.csv"), "w", encoding="utf-8", newline="") as fh:
        fh.write("path,title,authors,year,doi,journal,project,doc_type,version\n")
        fh.write("P7/raw/2024_core.txt,Deep-sea sediment core analysis,Li Wei,2024,"
                 "10.1000/xyz123,J Ocean,P7,data,v1\n")
        fh.write("P7/raw/copy_core.txt,Deep-sea sediment core analysis,Li Wei,2024,"
                 "10.1000/xyz123,J Ocean,P7,data,v1\n")
        fh.write("P7/raw/report.md,Working report,Li Wei,2024,,,P7,notes,v1\n")
        fh.write("P7/raw/report_v2.md,Working report,Li Wei,2024,,,P7,notes,v2\n")
    case = {"case_id": "synthetic-2bfd9194", "task": "archive project materials by rule",
            "materials": mats, "project": "P7",
            "directory_template": "{project}/{year}/{doc_type}/{filename}",
            "output_contract": CONTRACT}
    case_path = os.path.join(base, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return case_path, mats


def build_negative_materials_fixture(tmp):
    case_path, _ = build_positive_fixture(tmp)
    with open(case_path, encoding="utf-8") as fh:
        case = json.load(fh)
    case["materials"] = os.path.join(tmp, "case", "materials_absent")
    p = os.path.join(tmp, "case", "case_materials_absent.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return p


def run(case_path, work, out):
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    return subprocess.run([sys.executable, ENTRY, "--case", case_path,
                           "--work", work, "--out", out],
                          capture_output=True, text=True)


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def tree_hashes(root):
    got = {}
    for dirpath, dirnames, names in os.walk(root):
        dirnames.sort()
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            got[os.path.relpath(p, root)] = sha256(p)
    return got


def rejection_code(result, proc):
    """入口不输出 reason.code；按可观测证据归类（见 references/blocked-reasons.md）。"""
    if result is None:
        return "no_result_written" if proc.returncode else "not_rejected"
    if result.get("status") != "blocked":
        return "not_rejected"
    limits = str(result.get("limits") or "")
    if "kernel.py exited" in limits:
        return "case_missing_or_unparsable"
    if "scan_library.py exited" in limits:
        return "materials_missing_or_empty"
    return "blocked_unspecified"


def positive(tmp):
    case_path, mats = build_positive_fixture(tmp)
    out = os.path.join(OUT, "positive")
    work = os.path.join(tmp, "work_positive")
    if os.path.isdir(out):
        shutil.rmtree(out)
    before = tree_hashes(mats)
    proc = run(case_path, work, out)
    result = load(os.path.join(out, "result.json"))

    check("positive_exit_code", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("positive_result_written", result is not None, os.path.join(out, "result.json"))
    if result is None:
        return proc, None
    check("positive_status_ok", result.get("status") == "ok", "status=%s limits=%s"
          % (result.get("status"), result.get("limits")))
    lib = result.get("library") or []
    check("positive_all_sources_placed", len(lib) == 5, "library rows=%d" % len(lib))
    check("positive_copies_verified", all(r.get("verified") for r in lib) and lib,
          "unverified=%s" % [r.get("dest") for r in lib if not r.get("verified")])

    manifest_csv = os.path.join(out, "manifest.csv")
    check("positive_manifest_csv", os.path.exists(manifest_csv), manifest_csv)
    for name in ("metadata.csv", "operations.jsonl", "skipped.csv", "rollback.sh"):
        check("positive_artifact_%s" % name, os.path.exists(os.path.join(out, name)),
              os.path.join(out, name))

    hash_bad, missing = [], []
    for row in lib:
        p = os.path.join(out, "library", row["dest"])
        if not os.path.exists(p):
            missing.append(row["dest"])
        elif not row.get("duplicate_of") and sha256(p) != row.get("sha256"):
            hash_bad.append(row["dest"])
    check("positive_library_files_exist", not missing, "missing=%s" % (missing[:3] or "none"))
    check("positive_recomputed_hash_match", not hash_bad, "mismatch=%s" % (hash_bad[:3] or "none"))

    vr = result.get("version_relations") or {}
    kinds = sorted({g.get("kind") for g in vr.get("groups") or []})
    # 注意：ingest.py 只在 action=ingest 的记录上建 exact_duplicate 组，
    # 字节重复因此只体现在 manifest 的 duplicate_of 与 plan.counts 上，不在 groups 里。
    check("positive_variant_group", "name_variant" in kinds, "kinds=%s" % kinds)
    check("positive_version_chain", any(c.get("basis") for c in vr.get("chains") or []),
          "chains=%d" % len(vr.get("chains") or []))
    dup_rows = [r for r in lib if r.get("duplicate_of")]
    check("positive_duplicate_linked_not_copied", len(dup_rows) == 1,
          "duplicate_link rows=%d" % len(dup_rows))

    metrics = (result.get("checks") or {}).get("metrics") or {}
    check("positive_internal_checks_all_true", metrics and all(metrics.values()),
          "failed=%s" % [k for k, v in metrics.items() if not v])
    check("positive_contract_status_field", result.get("status") in ("ok", "partial", "blocked"),
          "status=%s" % result.get("status"))
    check("positive_sources_untouched", tree_hashes(mats) == before,
          "materials tree changed=%s" % (tree_hashes(mats) != before))
    return proc, result


def negative(tmp, name, case_path, expected_code):
    out = os.path.join(OUT, name)
    work = os.path.join(tmp, "work_" + name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    proc = run(case_path, work, out)
    result = load(os.path.join(out, "result.json"))
    code = rejection_code(result, proc)
    check("%s_rejected" % name, proc.returncode != 0 or (result or {}).get("status") == "blocked",
          "exit=%d status=%s" % (proc.returncode, (result or {}).get("status")))
    check("%s_reject_code" % name, code == expected_code, "code=%s expected=%s" % (code, expected_code))
    check("%s_no_library" % name,
          not os.path.isdir(os.path.join(out, "library")) or
          not os.listdir(os.path.join(out, "library")),
          os.path.join(out, "library"))
    return proc


def write_evidence(out, proc, result, started):
    os.makedirs(out, exist_ok=True)
    log = ["# selftest run log", "started_at: %s" % started,
           "finished_at: %s" % datetime.now().isoformat(timespec="seconds"),
           "exit_code: %s" % proc.returncode,
           "stdout:", proc.stdout.strip() or "(empty)",
           "stderr:", proc.stderr.strip() or "(empty)", ""]
    with open(os.path.join(out, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log))

    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic fixture"},
              {"ts": datetime.now().isoformat(timespec="seconds"), "event": "pipeline_exit",
               "detail": proc.returncode}]
    if result is not None:
        events.append({"ts": datetime.now().isoformat(timespec="seconds"),
                       "event": "result_status", "detail": result.get("status")})
    with open(os.path.join(out, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")

    lines = []
    for name in sorted(os.listdir(out)):
        p = os.path.join(out, name)
        if os.path.isfile(p) and name != "result_snapshot.sha":
            lines.append("%s  %s" % (sha256(p), name))
    for row in (result or {}).get("library") or []:
        p = os.path.join(out, "library", row.get("dest") or "")
        if os.path.isfile(p):
            lines.append("%s  library/%s" % (sha256(p), row["dest"]))
    with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(lines)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-2bfd9194-") as tmp:
        print("=== 正例 · 合成材料库（重复副本 + 同名变体） ===")
        proc, result = positive(tmp)
        print(proc.stdout.strip() or "(stdout 为空)")
        if proc.stderr.strip():
            print("stderr:", proc.stderr.strip()[:800])
        if result is not None:
            write_evidence(os.path.join(OUT, "positive"), proc, result, started)

        print("\n=== 负例 N1 · case 路径不存在 ===")
        p1 = negative(tmp, "negative_case_missing",
                      os.path.join(tmp, "absent_case.json"), "case_missing_or_unparsable")
        print(p1.stdout.strip() or "(stdout 为空)")

        print("\n=== 负例 N2 · materials 路径不存在 ===")
        p2 = negative(tmp, "negative_materials_missing",
                      build_negative_materials_fixture(os.path.join(tmp, "neg2")),
                      "materials_missing_or_empty")
        print(p2.stdout.strip() or "(stdout 为空)")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
