#!/usr/bin/env python3
"""duplicate_of / supersedes 版本链一致性检查与 gain_tool 探针。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
VERIFY = ROOT / "scripts" / "verify_library.py"
GAIN = ROOT / "scripts" / "gain_tool.py"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


with tempfile.TemporaryDirectory(prefix="lib_consistency_") as td:
    tmp = Path(td)
    lib = tmp / "library"
    (lib / "P").mkdir(parents=True)
    (lib / "P" / "a.txt").write_text("AAAA", encoding="utf-8")
    (lib / "P" / "b.txt").write_text("BBBB", encoding="utf-8")
    src = tmp / "src"
    src.mkdir()
    (src / "a.txt").write_text("AAAA", encoding="utf-8")
    (src / "b.txt").write_text("BBBB", encoding="utf-8")
    shaA, shaB = sha("AAAA"), sha("BBBB")
    inv = {"entries": [
        {"source": "s1", "path": str(src / "a.txt"), "rel": "a.txt", "sha256": shaA, "readable": True},
        {"source": "s2", "path": str(src / "b.txt"), "rel": "b.txt", "sha256": shaB, "readable": True},
    ], "roots": [str(src)], "skipped": []}
    plan = {"items": [
        {"rel": "a.txt", "action": "ingest", "dest": "P/a.txt", "sha256": shaA, "source": "s1"},
        {"rel": "b.txt", "action": "ingest", "dest": "P/b.txt", "sha256": shaB, "source": "s2"},
    ]}
    (tmp / "inventory.json").write_text(json.dumps(inv), encoding="utf-8")
    (tmp / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (tmp / "metadata.json").write_text(json.dumps({"metadata": []}), encoding="utf-8")
    (tmp / "operations.json").write_text(json.dumps({"counts": {"ingested": 2, "skipped": 0,
                                                                "duplicate_linked": 0}}), encoding="utf-8")
    (tmp / "rollback.sh").write_text("#!/bin/sh\nrm -f \"$BASE/library/P/a.txt\" \"$BASE/library/P/b.txt\"\n",
                                     encoding="utf-8")

    def base_manifest():
        return [
            {"dest": "P/a.txt", "source": "s1", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": None},
            {"dest": "P/b.txt", "source": "s2", "sha256": shaB, "bytes": 4, "verified": True, "duplicate_of": None},
        ]

    def run_verify(rows, versions):
        (tmp / "manifest.json").write_text(json.dumps({"library": rows}), encoding="utf-8")
        (tmp / "versions.json").write_text(json.dumps({"version_relations": versions}), encoding="utf-8")
        out = tmp / "checks.json"
        p = subprocess.run([sys.executable, str(VERIFY),
                            "--inventory", str(tmp / "inventory.json"), "--plan", str(tmp / "plan.json"),
                            "--metadata", str(tmp / "metadata.json"), "--manifest", str(tmp / "manifest.json"),
                            "--operations", str(tmp / "operations.json"), "--versions", str(tmp / "versions.json"),
                            "--library", str(lib), "--rollback", str(tmp / "rollback.sh"), "--out", str(out)],
                           capture_output=True, text=True, timeout=60)
        data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        return p, data.get("metrics", {}), data

    # 1. alias duplicate_of == dest with canonical row -> valid
    rows = base_manifest() + [{"dest": "P/a.txt", "source": "s0", "sha256": shaA, "bytes": 4,
                               "verified": True, "duplicate_of": "P/a.txt"}]
    p, m, data = run_verify(rows, {"groups": [], "chains": []})
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "duplicate_links_valid"), "")
    check("同 dest 别名行 duplicate_of 合法", m.get("duplicate_links_valid") is True, detail)

    # 2. duplicate_of target has different content
    rows = base_manifest() + [{"dest": "P/a2.txt", "source": "s3", "sha256": shaA, "bytes": 4,
                               "verified": True, "duplicate_of": "P/b.txt"}]
    p, m, data = run_verify(rows, {"groups": [], "chains": []})
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "duplicate_links_valid"), "")
    check("duplicate_of 指向不同内容判失败", m.get("duplicate_links_valid") is False and "content_differs" in detail, detail)

    # 3. dangling duplicate_of
    rows = base_manifest() + [{"dest": "P/a2.txt", "source": "s3", "sha256": shaA, "bytes": 4,
                               "verified": True, "duplicate_of": "P/zzz.txt"}]
    p, m, data = run_verify(rows, {"groups": [], "chains": []})
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "duplicate_links_valid"), "")
    check("duplicate_of 悬空引用判失败", m.get("duplicate_links_valid") is False and "dangling" in detail, detail)

    # 4. explicit duplicate cycle x<->y
    rows = base_manifest() + [
        {"dest": "P/x.txt", "source": "sx", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": "P/y.txt"},
        {"dest": "P/y.txt", "source": "sy", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": "P/x.txt"},
    ]
    p, m, data = run_verify(rows, {"groups": [], "chains": []})
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "duplicate_links_valid"), "")
    check("duplicate_of 循环引用判失败", m.get("duplicate_links_valid") is False and "cycle" in detail, detail)

    # 5. version chain: different content supersedes -> valid
    rows = base_manifest() + [
        {"dest": "P/rep_v1.txt", "source": "sv1", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": None},
        {"dest": "P/rep_v2.txt", "source": "sv2", "sha256": shaB, "bytes": 4, "verified": True, "duplicate_of": None},
    ]
    chains = {"groups": [], "chains": [{"stem": "rep", "order": ["P/rep_v1.txt", "P/rep_v2.txt"],
                                       "supersedes": {"P/rep_v2.txt": "P/rep_v1.txt"}}]}
    p, m, data = run_verify(rows, chains)
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "version_chain_valid"), "")
    check("版本链 supersedes 不同内容合法", m.get("version_chain_valid") is True, detail)

    # 6. supersedes identical content -> fail
    rows_same = base_manifest() + [
        {"dest": "P/rep_v1.txt", "source": "sv1", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": None},
        {"dest": "P/rep_v2.txt", "source": "sv2", "sha256": shaA, "bytes": 4, "verified": True, "duplicate_of": None},
    ]
    p, m, data = run_verify(rows_same, chains)
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "version_chain_valid"), "")
    check("supersedes 指向相同内容判失败", m.get("version_chain_valid") is False
          and "supersedes_identical_content" in detail, detail)

    # 7. supersedes cycle -> fail
    chains_cycle = {"groups": [], "chains": [{"stem": "rep", "order": ["P/rep_v1.txt", "P/rep_v2.txt"],
                                             "supersedes": {"P/rep_v2.txt": "P/rep_v1.txt",
                                                            "P/rep_v1.txt": "P/rep_v2.txt"}}]}
    p, m, data = run_verify(rows, chains_cycle)
    detail = next((i["detail"] for i in data.get("items", []) if i["name"] == "version_chain_valid"), "")
    check("supersedes 循环判失败", m.get("version_chain_valid") is False and "cycle" in detail, detail)

    # ---- gain_tool ----
    def make_result(filled=True, ok_checks=True, sha_b="B" * 64):
        meta_row = {"title": "T", "authors": "A", "year": "2020", "doi": "10.1/x", "journal": "J",
                    "project": "P", "doc_type": "data", "version": "v1"} if filled else {"title": "T"}
        return {"case_id": "lib-1", "status": "ok" if ok_checks else "partial",
                "library": [
                    {"dest": "P/a.txt", "source": "s1", "sha256": "A" * 64, "verified": True, "duplicate_of": None},
                    {"dest": "P/b.txt", "source": "s2", "sha256": sha_b, "verified": True, "duplicate_of": None}],
                "metadata": [meta_row],
                "checks": {"metrics": {"a": True, "b": ok_checks}},
                "uncertainty": [] if ok_checks else ["u"],
                "failures": [] if ok_checks else [{"x": 1}],
                "recovery": {"restore_map": {"P/a.txt": "s1"}},
                "version_relations": {"chains": []}}

    base_r, cand_r = make_result(False, False), make_result(True, True)
    (tmp / "base.json").write_text(json.dumps(base_r), encoding="utf-8")
    (tmp / "cand.json").write_text(json.dumps(cand_r), encoding="utf-8")
    (tmp / "cand_other.json").write_text(json.dumps(make_result(True, True, sha_b="C" * 64)), encoding="utf-8")

    def run_gain(args):
        return subprocess.run([sys.executable, str(GAIN)] + args, capture_output=True, text=True, timeout=60)

    r1 = run_gain(["measure", str(tmp / "base.json"), "--out", str(tmp / "bm.json")])
    r2 = run_gain(["measure", str(tmp / "cand.json"), "--out", str(tmp / "cm.json")])
    bm = json.loads((tmp / "bm.json").read_text(encoding="utf-8"))
    check("measure 指标：filled 与 checks_failed",
          r1.returncode == 0 and bm["metrics"]["checks_failed"] == 1
          and bm["metrics"]["required_filled"] == 1 and bm["input_fingerprint"], bm["metrics"])
    r3 = run_gain(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"), "--out", str(tmp / "g.json")])
    gain = json.loads((tmp / "g.json").read_text(encoding="utf-8"))
    check("compare improved", r3.returncode == 0 and gain["summary"]["verdict"] == "improved"
          and gain["same_input"] is True, gain["summary"])
    (tmp / "claim_bad.json").write_text(json.dumps({"checks_failed": 9}), encoding="utf-8")
    r4 = run_gain(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"),
                   "--claim", str(tmp / "claim_bad.json"), "--out", str(tmp / "bad.json")])
    check("claim 不一致退出码 1", r4.returncode == 1
          and json.loads((tmp / "bad.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "claim_mismatch")
    run_gain(["measure", str(tmp / "cand_other.json"), "--out", str(tmp / "om.json")])
    r5 = run_gain(["compare", str(tmp / "bm.json"), str(tmp / "om.json"), "--out", str(tmp / "mis.json")])
    gmis = json.loads((tmp / "mis.json").read_text(encoding="utf-8"))
    check("不同输入批次判 input_mismatch 且退出码 1",
          r5.returncode == 1 and gmis["summary"]["verdict"] == "input_mismatch" and gmis["same_input"] is False,
          gmis["summary"])
    r6 = run_gain(["inject", str(tmp / "cand.json"), "--gain", str(tmp / "g.json"), "--out", str(tmp / "out.json")])
    inj = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
    check("inject 写入 gain 块", r6.returncode == 0 and "gain" in inj
          and len(inj["gain"].get("computation_commands", [])) >= 4, inj.get("gain", {}).keys())

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
